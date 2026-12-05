--!strict
-- A creature's own skinned rig in Studio, in Edit (references/rigs/creature-studio.md). creature_studio.py sends the data and
-- calls these; call them directly for anything else.
--
--   preview(bundle, options?) -> Model
--       The creature as Blender built it (creature_kit.bundle), with no upload: an EditableMesh with its bones and weights, a
--       Bone instance for each, an EditableImage for its colour map. It renders, bends and plays clips like an imported rig,
--       and lives in this Studio session only: a preview is neither saved with the place nor published. The bundle's
--       Shells (creature_kit's shell: glass, a visor, a glowing orb) come as rigid MeshParts in their own colour,
--       transparency and material, each held on its bone (hold).
--   paint(model, map)
--       Writes the colour map's pixels (or a band of rows) into the preview. Colour only, on the part's own texture: a
--       SurfaceAppearance fed from EditableImages rendered as chrome (colour alone, or with roughness 0.85 and metalness
--       0), so gloss, metal and normal maps are judged in Blender and on the imported asset.
--   setup(model, options?) -> string
--       The clean rig around a skinned mesh, imported or previewed: an invisible RootPart (the PrimaryPart, the collision
--       box, the thing scripts move) with the mesh on a Motor6D from it, the pivot on the floor under the creature, an
--       AnimationController with its Animator, the mesh itself out of collisions and queries. Runs twice safely. The joint
--       is a Motor6D because clips are built down Motor6Ds and Bones: on a WeldConstraint every clip came out with keys
--       and no poses, and the rig never left its rest pose.
--       options: Front (the way the creature faces as it stands, default -Z), Anchored (default true), Collide (default
--       true), Collider (the box's size, default the body's box), Root (the root part's name, default "RootPart"; never a
--       bone's name), DoubleSided (default true: both sides of every face are
--       drawn, so a thin ear, an open mouth or a face wound the wrong way never shows a hole).
--   maps(model, maps) -> string
--       The uploaded maps onto an imported creature's skinned mesh: { Color, Rough, Metal, Normal, Glow }, each an image's
--       content id (a string, "rbxassetid://123") or a Decal asset's id (a number, as upload_asset.py returns: its image is
--       looked up). Colour alone goes on the part's TextureID; any other map makes one SurfaceAppearance holding them all
--       (Glow is its emissive mask). Runs twice safely: the SurfaceAppearance it made before is replaced.
--   hold(model, part, bone) -> RigidConstraint
--       A rigid part that cannot share the body's mesh or material (a glass dome, a lantern, a saddle, a held item) kept on
--       a bone where it stands: an Attachment in the part at the bone's frame, a RigidConstraint from the bone to it, the
--       part out of physics and inside the model. In Play, over a run that moved the head bone 0.40 studs, a part held
--       this way stayed within 0.0000 studs and 0.04 degrees of the bone on the server and on a client. Runs twice safely.
--   audit(model, expect?) -> ({ Finding }, string)
--       What an import or a setup got wrong. expect (from the bundle): Bones (names), Height (studs), Triangles.
--
-- A preview made permanent, with no file and no key: Studio uploads its own objects (AssetService:CreateAssetAsync, which
-- asks nothing first). Every call below that uploads makes an asset that can be archived and never deleted: the owner's
-- go-ahead comes first, and one asset of a kind goes up and is approved before the next. Publish through
-- creature_studio.py publish: its script also refuses an owner that is not the place's own, answers a repeated call with
-- the id it gave before, and keeps every id in a receipt. Called bare, these two functions upload every time.
--   publishMesh(model, partName, name, owner) -> number
--       Uploads the EditableMesh a preview's part holds, its bones and weights with it, and returns the Mesh asset's id.
--       owner: { Id, Group (true for a group's id), Description? }: the experience's owner, or it cannot load the asset.
--   stage(slot, map), publishMap(slot, name, owner) -> number
--       stage writes a map's pixels (or a band of rows) into an EditableImage kept in ServerStorage.__CreaturePublish;
--       publishMap uploads it as an Image and returns its id. A side is 1,024 pixels at most (EditableImage's limit).
--   adopt(model, meshes, maps?, wait?, more?) -> string
--       The rig takes what was published: each part named in `meshes` ({ [part name] = mesh asset id }) is given its
--       asset's mesh in place (ApplyMesh: its bones, joints and constraints stay), waiting up to `wait` seconds (120) for
--       an asset still being processed; `maps` go on as maps() puts them. The model then stops being a preview, so it
--       is saved with the place, unless `more` says another call follows (the meshes first, the maps once they are up).
--
-- Load as SKILL.md (Scripts) describes.

local AssetService = game:GetService("AssetService")
local EncodingService = game:GetService("EncodingService")
local InsertService = game:GetService("InsertService")

local CreatureRig = {}

export type Finding = { Severity: "error" | "warn", Path: string, Rule: string, Detail: string }
export type Packed = { B: string, Z: boolean? }
export type Map = { W: number, H: number, B: string, Z: boolean?, Y: number?, Rows: number? }
export type BundleBone = { Name: string, Parent: number, Head: { number }, Deform: boolean? }
export type BundleShell = {
	Name: string,
	Bone: string,
	Color: { number },
	Transparency: number,
	Material: string,
	Vertices: number,
	Faces: number,
	At: { number },
	P: Packed,
	N: Packed,
	F: Packed,
}
export type Bundle = {
	Name: string,
	Vertices: number,
	Faces: number,
	Size: { number },
	Centre: { number },
	Floor: number,
	P: Packed,
	N: Packed,
	UV: Packed,
	F: Packed,
	BI: Packed,
	BW: Packed,
	Bones: { BundleBone },
	Maps: { [string]: Map }?,
	Shells: { BundleShell }?,
}
export type PreviewOptions = { Parent: Instance?, At: Vector3?, Name: string? }
export type SetupOptions = { Front: Vector3?, Anchored: boolean?, Collide: boolean?, Collider: Vector3?, DoubleSided: boolean?, Root: string? }
export type Expect = { Bones: { string }?, Height: number?, Triangles: number? }
export type MapIds = { Color: (string | number)?, Rough: (string | number)?, Metal: (string | number)?, Normal: (string | number)?, Glow: (string | number)? }
export type Owner = { Id: number, Group: boolean?, Description: string?, Other: boolean? }

local STAGE = "__CreaturePublish" -- in ServerStorage: an EditableImage lives while an instance shows it

local function bytes(field: Packed): buffer
	local raw = EncodingService:Base64Decode(buffer.fromstring(field.B))
	if field.Z then
		raw = EncodingService:DecompressBuffer(raw, Enum.CompressionAlgorithm.Zstd)
	end
	return raw
end

local function skinned(model: Instance): { MeshPart }
	local found = {}
	for _, d in model:GetDescendants() do
		if d:IsA("MeshPart") and (d.HasSkinnedMesh or d:FindFirstChildWhichIsA("Bone", true) ~= nil) then
			table.insert(found, d)
		end
	end
	return found
end

function CreatureRig.paint(model: Model, map: Map)
	local part = skinned(model)[1]
	if not part then
		error("paint: the model has no skinned mesh", 0)
	end
	local held = part.TextureContent
	local img = held.Object :: EditableImage?
	if not img then
		local made = AssetService:CreateEditableImage({ Size = Vector2.new(map.W, map.H) })
		part.TextureContent = Content.fromObject(made)
		img = made
	end
	assert(img, "paint: no image")
	img:WritePixelsBuffer(Vector2.new(0, map.Y or 0), Vector2.new(map.W, map.Rows or map.H), bytes(map))
end

-- A shell of the bundle as a rigid MeshPart about its own middle, in its colour, transparency and material.
local function shellPart(shell: BundleShell): MeshPart
	local mesh = AssetService:CreateEditableMesh()
	local pos, nor, tri = bytes(shell.P), bytes(shell.N), bytes(shell.F)
	local positions, normals = table.create(shell.Vertices), table.create(shell.Vertices)
	for i = 0, shell.Vertices - 1 do
		positions[i + 1] = Vector3.new(buffer.readf32(pos, i * 12), buffer.readf32(pos, i * 12 + 4), buffer.readf32(pos, i * 12 + 8))
		local n = Vector3.new(buffer.readi8(nor, i * 3), buffer.readi8(nor, i * 3 + 1), buffer.readi8(nor, i * 3 + 2))
		normals[i + 1] = if n.Magnitude > 0 then n.Unit else Vector3.yAxis
	end
	local vIds = mesh:BatchAdd(Enum.MeshAttribute.Vertex, positions)
	local nIds = mesh:BatchAdd(Enum.MeshAttribute.Normal, normals)
	local faces, faceNormals = table.create(shell.Faces), table.create(shell.Faces)
	for i = 0, shell.Faces - 1 do
		local a, b, c = buffer.readu16(tri, i * 6) + 1, buffer.readu16(tri, i * 6 + 2) + 1, buffer.readu16(tri, i * 6 + 4) + 1
		faces[i + 1] = { vIds[a], vIds[b], vIds[c] }
		faceNormals[i + 1] = { nIds[a], nIds[b], nIds[c] }
	end
	mesh:BatchSetFaceAttributes(mesh:BatchAdd(Enum.MeshAttribute.Face, faces), faceNormals)
	task.wait()
	local part = AssetService:CreateMeshPartAsync(Content.fromObject(mesh), { CollisionFidelity = Enum.CollisionFidelity.Box })
	part.Name = shell.Name
	part.Anchored = true
	part.DoubleSided = true
	part.Color = Color3.fromRGB(shell.Color[1], shell.Color[2], shell.Color[3])
	part.Transparency = shell.Transparency
	local known, material = pcall(function(): Enum.Material
		return (Enum.Material :: any)[shell.Material]
	end)
	part.Material = if known and material then material else Enum.Material.Glass
	return part
end

function CreatureRig.preview(bundle: Bundle, options: PreviewOptions?): Model
	local settings: PreviewOptions = options or {}
	local mesh = AssetService:CreateEditableMesh()
	local nv, nf = bundle.Vertices, bundle.Faces
	local pos, nor, uvs, tri, bi, bw = bytes(bundle.P), bytes(bundle.N), bytes(bundle.UV), bytes(bundle.F), bytes(bundle.BI), bytes(bundle.BW)
	local positions, normals, coords = table.create(nv), table.create(nv), table.create(nv)
	for i = 0, nv - 1 do
		positions[i + 1] = Vector3.new(buffer.readf32(pos, i * 12), buffer.readf32(pos, i * 12 + 4), buffer.readf32(pos, i * 12 + 8))
		local n = Vector3.new(buffer.readi8(nor, i * 3), buffer.readi8(nor, i * 3 + 1), buffer.readi8(nor, i * 3 + 2))
		normals[i + 1] = if n.Magnitude > 0 then n.Unit else Vector3.yAxis
		coords[i + 1] = Vector2.new(buffer.readu16(uvs, i * 4) / 65535, buffer.readu16(uvs, i * 4 + 2) / 65535)
	end
	local vIds = mesh:BatchAdd(Enum.MeshAttribute.Vertex, positions)
	local nIds = mesh:BatchAdd(Enum.MeshAttribute.Normal, normals)
	local uIds = mesh:BatchAdd(Enum.MeshAttribute.UV, coords)
	local faces, faceNormals, faceCoords = table.create(nf), table.create(nf), table.create(nf)
	for i = 0, nf - 1 do
		local a, b, c = buffer.readu16(tri, i * 6) + 1, buffer.readu16(tri, i * 6 + 2) + 1, buffer.readu16(tri, i * 6 + 4) + 1
		faces[i + 1] = { vIds[a], vIds[b], vIds[c] }
		faceNormals[i + 1] = { nIds[a], nIds[b], nIds[c] }
		faceCoords[i + 1] = { uIds[a], uIds[b], uIds[c] }
	end
	local fIds = mesh:BatchAdd(Enum.MeshAttribute.Face, faces)
	mesh:BatchSetFaceAttributes(fIds, faceNormals)
	mesh:BatchSetFaceAttributes(fIds, faceCoords)
	local boneIds = table.create(#bundle.Bones)
	for i, b in bundle.Bones do
		boneIds[i] = mesh:AddBone({
			Name = b.Name,
			ParentId = if b.Parent > 0 then boneIds[b.Parent] else nil,
			CFrame = CFrame.new(b.Head[1], b.Head[2], b.Head[3]),
			Virtual = false,
		})
	end
	for i = 0, nv - 1 do
		local ids, weights = {}, {}
		for k = 0, 3 do
			local w = buffer.readu8(bw, i * 4 + k)
			if w > 0 then
				table.insert(ids, boneIds[buffer.readu8(bi, i * 4 + k) + 1])
				table.insert(weights, w / 255)
			end
		end
		mesh:SetVertexBones(vIds[i + 1], ids)
		mesh:SetVertexBoneWeights(vIds[i + 1], weights)
	end
	mesh:RemoveUnused()
	task.wait()

	local part = AssetService:CreateMeshPartAsync(Content.fromObject(mesh), { CollisionFidelity = Enum.CollisionFidelity.Box })
	part.Name = bundle.Name
	part.Anchored = true
	part.Material = Enum.Material.SmoothPlastic
	part.DoubleSided = true
	local made: { Instance } = {}
	for i, b in bundle.Bones do
		local bone = Instance.new("Bone")
		bone.Name = b.Name
		local head = Vector3.new(b.Head[1], b.Head[2], b.Head[3])
		if b.Parent > 0 then
			local up = bundle.Bones[b.Parent].Head
			bone.CFrame = CFrame.new(head - Vector3.new(up[1], up[2], up[3]))
			bone.Parent = made[b.Parent]
		else
			bone.CFrame = CFrame.new(head)
			bone.Parent = part
		end
		made[i] = bone
	end
	local model = Instance.new("Model")
	model.Name = settings.Name or bundle.Name
	model:SetAttribute("CreaturePreview", true)
	part.Parent = model
	-- The mesh's own origin is its box's centre: stand its lowest point on `At` (default the origin).
	local at = settings.At or Vector3.zero
	part.CFrame = CFrame.new(at + Vector3.new(0, bundle.Size[2] / 2, 0))
	local colour = if bundle.Maps then bundle.Maps.Color else nil
	if colour and colour.B then
		CreatureRig.paint(model, colour)
	end
	model.Parent = settings.Parent or workspace
	local shells: { BundleShell } = bundle.Shells or {}
	for _, shell in shells do
		local held = shellPart(shell)
		held.CFrame = part.CFrame * CFrame.new(shell.At[1], shell.At[2], shell.At[3]) -- At: from the creature's middle to the shell's
		CreatureRig.hold(model, held, shell.Bone)
	end
	return model
end

-- The parts' box, in the world or in `frame`'s own axes.
local function bounds(parts: { MeshPart }, frame: CFrame?): (Vector3, Vector3)
	local lo, hi = Vector3.one * math.huge, Vector3.one * -math.huge
	for _, part in parts do
		local half = part.Size / 2
		for _, sx in { -1, 1 } do
			for _, sy in { -1, 1 } do
				for _, sz in { -1, 1 } do
					local corner = part.CFrame:PointToWorldSpace(Vector3.new(half.X * sx, half.Y * sy, half.Z * sz))
					if frame then
						corner = frame:PointToObjectSpace(corner)
					end
					lo, hi = lo:Min(corner), hi:Max(corner)
				end
			end
		end
	end
	return lo, hi
end

function CreatureRig.setup(model: Model, options: SetupOptions?): string
	local settings: SetupOptions = options or {}
	local meshes = skinned(model)
	if #meshes == 0 then
		error(`setup: {model:GetFullName()} has no skinned MeshPart (import it with its armature, or run preview)`, 0)
	end
	local did = {}
	-- The box is measured in the root's own frame, so a creature that faces another way gets its length along its front.
	local front = settings.Front or -Vector3.zAxis
	front = Vector3.new(front.X, 0, front.Z)
	if front.Magnitude < 1e-6 then
		error("setup: Front points straight up or down: give the way the creature faces along the ground", 0)
	end
	local facing = CFrame.lookAt(Vector3.zero, front.Unit)
	local lo, hi = bounds(meshes, facing)
	local size = settings.Collider or (hi - lo)
	local centre = facing:PointToWorldSpace(Vector3.new((lo.X + hi.X) / 2, lo.Y + size.Y / 2, (lo.Z + hi.Z) / 2))
	local rootName = settings.Root or "RootPart"
	for _, mesh in meshes do
		if mesh:FindFirstChild(rootName, true) then
			error(`setup: a bone is named {rootName}: pass Root = another name for the root part`, 0)
		end
	end
	local root = model:FindFirstChild(rootName)
	if root and not root:IsA("BasePart") then
		error(`setup: {root:GetFullName()} is a {root.ClassName}: {rootName} is the rig's root part`, 0)
	end
	local rootPart = root :: BasePart?
	if not rootPart then
		local part = Instance.new("Part")
		part.Name = rootName
		part.Parent = model
		rootPart = part
		table.insert(did, `made {rootName}`)
	end
	assert(rootPart, "setup: no root part")
	for _, joint in model:GetDescendants() do
		if (joint:IsA("Motor6D") or joint:IsA("WeldConstraint") or joint:IsA("Weld")) and joint.Part0 == rootPart and joint.Part1 and table.find(meshes, joint.Part1 :: any) then
			joint:Destroy()
		end
	end
	rootPart.Anchored = true
	rootPart.Size = size
	rootPart.CFrame = facing.Rotation + centre
	rootPart.Transparency = 1
	rootPart.CanCollide = settings.Collide ~= false
	rootPart.CastShadow = false
	rootPart.PivotOffset = CFrame.new(0, -size.Y / 2, 0)
	model.PrimaryPart = rootPart
	for _, mesh in meshes do
		mesh.Anchored = false
		mesh.CanCollide = false
		mesh.CanTouch = false
		mesh.CanQuery = false
		mesh.Massless = true
		mesh.DoubleSided = settings.DoubleSided ~= false
		local motor = Instance.new("Motor6D")
		motor.Name = mesh.Name
		motor.Part0 = rootPart
		motor.Part1 = mesh
		motor.C0 = rootPart.CFrame:ToObjectSpace(mesh.CFrame)
		motor.Parent = rootPart
	end
	table.insert(did, `joined {#meshes} mesh{if #meshes == 1 then "" else "es"} to {rootName} ({string.format("%.2f x %.2f x %.2f", size.X, size.Y, size.Z)})`)
	rootPart.Anchored = settings.Anchored ~= false
	if not model:FindFirstChildOfClass("Humanoid") then
		local controller = model:FindFirstChildOfClass("AnimationController")
		if not controller then
			local added = Instance.new("AnimationController")
			added.Parent = model
			controller = added
			table.insert(did, "added an AnimationController")
		end
		assert(controller, "setup: no controller")
		if not controller:FindFirstChildOfClass("Animator") then
			Instance.new("Animator").Parent = controller
			table.insert(did, "added its Animator")
		end
	end
	return table.concat(did, "; ")
end

local HOLD = "CreatureHold"

function CreatureRig.hold(model: Model, part: BasePart, boneName: string): RigidConstraint
	local bone: Bone? = nil
	for _, mesh in skinned(model) do
		for _, d in mesh:GetDescendants() do
			if d:IsA("Bone") and d.Name == boneName then
				bone = d
			end
		end
	end
	if not bone then
		error(`hold: {model:GetFullName()} has no bone named {boneName}`, 0)
	end
	if table.find(skinned(model), part :: any) or part == model.PrimaryPart then
		error(`hold: {part:GetFullName()} is the creature's own mesh or root part`, 0)
	end
	for _, d in part:GetChildren() do
		if d.Name == HOLD and (d:IsA("RigidConstraint") or d:IsA("Attachment")) then
			d:Destroy()
		end
	end
	part.Parent = model
	local grip = Instance.new("Attachment")
	grip.Name = HOLD
	grip.CFrame = part.CFrame:ToObjectSpace(bone.TransformedWorldCFrame)
	grip.Parent = part
	local constraint = Instance.new("RigidConstraint")
	constraint.Name = HOLD
	constraint.Attachment0 = bone
	constraint.Attachment1 = grip
	constraint.Parent = part
	part.Anchored = false
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.Massless = true
	return constraint
end

-- upload_asset.py gives a Decal asset's id, and a Decal holds a different id for its image.
local function image(id: string | number): string
	if typeof(id) == "string" then
		return id
	end
	local loaded = InsertService:LoadAsset(id)
	local decal = loaded:FindFirstChildWhichIsA("Decal", true)
	local texture = if decal then decal.Texture else nil
	loaded:Destroy()
	if not texture then
		error(`maps: asset {id} holds no Decal: pass an image's content id as a string`, 0)
	end
	return texture
end

function CreatureRig.maps(model: Model, maps: MapIds): string
	local meshes = skinned(model)
	if #meshes == 0 then
		error(`maps: {model:GetFullName()} has no skinned MeshPart`, 0)
	end
	local ids: { [string]: string } = {}
	for slot, id in maps :: { [string]: string | number } do
		ids[slot] = image(id)
	end
	local pbr = ids.Rough ~= nil or ids.Metal ~= nil or ids.Normal ~= nil or ids.Glow ~= nil
	for _, mesh in meshes do
		local old = mesh:FindFirstChildOfClass("SurfaceAppearance")
		if old then
			old:Destroy()
		end
		if not pbr then
			mesh.TextureID = ids.Color or ""
			continue
		end
		local surface = Instance.new("SurfaceAppearance")
		if ids.Color then
			surface.ColorMap = ids.Color
		end
		if ids.Rough then
			surface.RoughnessMap = ids.Rough
		end
		if ids.Metal then
			surface.MetalnessMap = ids.Metal
		end
		if ids.Normal then
			surface.NormalMap = ids.Normal
		end
		if ids.Glow then
			surface.EmissiveMaskContent = Content.fromUri(ids.Glow)
		end
		surface.Parent = mesh
	end
	local slots = {}
	for slot in ids do
		table.insert(slots, slot)
	end
	table.sort(slots)
	return `{if pbr then "a SurfaceAppearance" else "TextureID"} on {#meshes} mesh{if #meshes == 1 then "" else "es"}: {table.concat(slots, ", ")}`
end

local function staged(slot: string, make: boolean): ImageLabel?
	local store = game:GetService("ServerStorage")
	local folder = store:FindFirstChild(STAGE)
	if not folder then
		if not make then
			return nil
		end
		local made = Instance.new("Folder")
		made.Name = STAGE
		made.Archivable = false
		made.Parent = store
		folder = made
	end
	local label = (folder :: Instance):FindFirstChild(slot)
	if not label and make then
		local made = Instance.new("ImageLabel")
		made.Name = slot
		made.Parent = folder
		label = made
	end
	return if label and label:IsA("ImageLabel") then label else nil
end

function CreatureRig.stage(slot: string, map: Map)
	if map.W > 1024 or map.H > 1024 then
		error(`stage: the {slot} map is {map.W} x {map.H}: an EditableImage holds 1,024 a side at most, so upload this one from its file`, 0)
	end
	local label = staged(slot, true) :: ImageLabel
	local img = label.ImageContent.Object :: EditableImage?
	if not img or img.Size ~= Vector2.new(map.W, map.H) then
		local made = AssetService:CreateEditableImage({ Size = Vector2.new(map.W, map.H) })
		label.ImageContent = Content.fromObject(made)
		img = made
	end
	assert(img, "stage: no image")
	img:WritePixelsBuffer(Vector2.new(0, map.Y or 0), Vector2.new(map.W, map.Rows or map.H), bytes(map))
end

local function upload(object: Object, kind: Enum.AssetType, name: string, owner: Owner): number
	if typeof(owner.Id) ~= "number" or owner.Id <= 0 then
		error("publish: name the owner, { Id = the experience's creator, Group = true for a group }", 0)
	end
	local result, id = AssetService:CreateAssetAsync(object, kind, {
		Name = name,
		Description = owner.Description or "Made with CreatureRig",
		CreatorId = owner.Id,
		CreatorType = if owner.Group then Enum.AssetCreatorType.Group else Enum.AssetCreatorType.User,
	})
	if result ~= Enum.CreateAssetResult.Success or typeof(id) ~= "number" then
		error(`publish: {name} was not created: {result} {id}`, 0)
	end
	return id
end

local function named(model: Model, partName: string): MeshPart
	for _, d in model:GetDescendants() do
		if d:IsA("MeshPart") and d.Name == partName then
			return d
		end
	end
	error(`{model:GetFullName()} has no MeshPart named {partName}`, 0)
end

function CreatureRig.publishMesh(model: Model, partName: string, name: string, owner: Owner): number
	local part = named(model, partName)
	local mesh = part.MeshContent.Object
	if not mesh or not mesh:IsA("EditableMesh") then
		error(`publish: {part:GetFullName()} holds no EditableMesh: it is published already, or it was imported`, 0)
	end
	return upload(mesh, Enum.AssetType.Mesh, name, owner)
end

function CreatureRig.publishMap(slot: string, name: string, owner: Owner): number
	local label = staged(slot, false)
	local img = if label then label.ImageContent.Object else nil
	if not label or not img then
		error(`publish: no map is staged as {slot}`, 0)
	end
	local id = upload(img, Enum.AssetType.Image, name, owner)
	label:Destroy()
	return id
end

function CreatureRig.adopt(model: Model, meshes: { [string]: number }, maps: MapIds?, wait: number?, more: boolean?): string
	local names = {}
	for partName in meshes do
		table.insert(names, partName)
	end
	table.sort(names)
	local limit = wait or 120
	for _, partName in names do
		local part, id = named(model, partName), meshes[partName]
		local source: MeshPart? = nil
		local why = ""
		local started = os.clock()
		repeat
			local ok, made = pcall(function(): MeshPart
				return AssetService:CreateMeshPartAsync(Content.fromAssetId(id), { CollisionFidelity = Enum.CollisionFidelity.Box })
			end)
			if ok and made.MeshSize.Magnitude > 0 then
				source = made
			else
				why = if ok then "it loaded empty" else tostring(made)
				if os.clock() - started < limit then
					task.wait(5)
				end
			end
		until source or os.clock() - started >= limit
		if not source then
			error(`adopt: mesh {id} did not load in {limit} s ({why}): an asset is processed and reviewed after its upload; run this again`, 0)
		end
		part:ApplyMesh(source)
		source:Destroy()
		if part.MeshId == "" then
			error(`adopt: {part:GetFullName()} took no mesh from asset {id}`, 0)
		end
	end
	local did = {}
	if #names > 0 then
		table.insert(did, `{#names} mesh{if #names == 1 then "" else "es"} from the published asset{if #names == 1 then "" else "s"}`)
	end
	if maps and next(maps :: { [string]: any }) ~= nil then
		for _, mesh in skinned(model) do
			mesh.TextureID = "" -- the preview's own image, which no saved place can hold
		end
		table.insert(did, CreatureRig.maps(model, maps))
	end
	if not more then
		model:SetAttribute("CreaturePreview", nil)
		local folder = game:GetService("ServerStorage"):FindFirstChild(STAGE)
		if folder then
			folder:Destroy() -- a map staged and found uploaded already is still in it
		end
	end
	return table.concat(did, "; ")
end

local function triangles(part: MeshPart): number?
	local content = part.MeshContent
	local ok, mesh = pcall(function(): EditableMesh
		if content.Object then
			return content.Object :: EditableMesh
		end
		return AssetService:CreateEditableMeshAsync(content)
	end)
	if not ok then
		return nil
	end
	local count = 0
	local okFaces, faces = pcall(function()
		return mesh:GetFaces()
	end)
	if not okFaces then
		return nil
	end
	for _, face in faces do
		count += if #mesh:GetFaceVertices(face) == 4 then 2 else 1
	end
	return count
end

function CreatureRig.audit(model: Model, expect: Expect?): ({ Finding }, string)
	local findings: { Finding } = {}
	local function add(severity: "error" | "warn", instance: Instance, rule: string, detail: string)
		table.insert(findings, { Severity = severity, Path = instance:GetFullName(), Rule = rule, Detail = detail })
	end
	local wanted: Expect = expect or {}
	local meshes = skinned(model)
	if #meshes == 0 then
		add("error", model, "skinned", "no MeshPart is skinned: the mesh came in rigid (export it with its armature and weights)")
	elseif #meshes > 1 then
		add("warn", model, "meshes", `{#meshes} skinned meshes: join them in Blender (one mesh, one material, one armature)`)
	end
	local names: { [string]: Instance } = {}
	for _, mesh in meshes do
		for _, d in mesh:GetDescendants() do
			if d:IsA("Bone") then
				if names[d.Name] then
					add("error", d, "bones", `two bones are named {d.Name}`)
				end
				names[d.Name] = d
			end
		end
		if mesh.CanCollide then
			add("warn", mesh, "collide", "the skinned mesh collides, and bending never moves its collision: let the root part collide (setup)")
		end
		local textured = mesh.TextureID ~= "" or mesh.TextureContent.Object ~= nil or mesh:FindFirstChildOfClass("SurfaceAppearance") ~= nil
		if not textured then
			add("warn", mesh, "texture", "no texture and no SurfaceAppearance")
		end
		local count = triangles(mesh)
		if count then
			if count > 20000 then
				add("error", mesh, "triangles", `{count} triangles: over 20,000 Roblox simplifies the mesh itself`)
			elseif wanted.Triangles and math.abs(count - wanted.Triangles) > 0.02 * wanted.Triangles then
				add("warn", mesh, "triangles", `{count} triangles, {wanted.Triangles} were built: the import changed the mesh`)
			end
		end
	end
	if wanted.Bones then
		local missing = {}
		for _, name in wanted.Bones do
			if not names[name] then
				table.insert(missing, name)
			end
		end
		if #missing > 0 then
			add("error", model, "bones", `the rig lacks {#missing} bones ({table.concat(missing, ", ", 1, math.min(6, #missing))}): a bone with no weight is dropped on import unless Keep Zero Influence Bones is on`)
		end
	end
	for _, d in model:GetDescendants() do
		if d:IsA("Motor6D") or d:IsA("Weld") then
			local carried = (d :: JointInstance).Part1
			if carried and names[carried.Name] then
				add("error", d, "motor", `{carried.Name} came in as a part on a joint, not a bone: a mesh object carried a bone's name`)
			end
		end
	end
	if #meshes > 0 then
		local lo, hi = bounds(meshes)
		local height = hi.Y - lo.Y
		if wanted.Height and math.abs(height - wanted.Height) > 0.02 * wanted.Height then
			add("error", model, "scale", string.format("%.2f studs tall, %.2f built (x%.3g): the file's unit scale", height, wanted.Height, height / wanted.Height))
		end
		local root = model.PrimaryPart
		if not root then
			add("error", model, "root", "no PrimaryPart: run setup")
		else
			if root:IsA("MeshPart") and table.find(meshes, root) then
				add("warn", root, "root", "the skinned mesh is the PrimaryPart: scripts and collisions want a plain root part (setup)")
			end
			local floor = model:GetPivot().Position.Y
			if math.abs(floor - lo.Y) > 0.05 then
				add("warn", model, "pivot", string.format("the pivot is %.2f studs %s the feet: PivotTo will not stand it on the ground", math.abs(floor - lo.Y), if floor > lo.Y then "above" else "below"))
			end
			for _, mesh in meshes do
				if mesh ~= root and mesh.Anchored then
					add("warn", mesh, "anchored", "the mesh is anchored on its own: join it to the root part and anchor only that")
				end
				if mesh ~= root then
					local joined = false
					for _, d in model:GetDescendants() do
						if d:IsA("Motor6D") and d.Part1 == mesh then
							joined = true
						end
					end
					if not joined then
						add("error", mesh, "joint", "no Motor6D holds the mesh to the root part: clips are built down Motor6Ds and Bones, so none will move it (setup)")
					end
				end
			end
		end
	end
	-- Any other part must ride on something: a bone (hold), the root or another part.
	local joined: { [Instance]: boolean } = {}
	for _, d in model:GetDescendants() do
		if d:IsA("JointInstance") or d:IsA("WeldConstraint") then
			local joint = d :: any
			if joint.Part0 and joint.Part1 then
				joined[joint.Part0], joined[joint.Part1] = true, true
			end
		elseif d:IsA("Constraint") and d.Attachment0 and d.Attachment1 then
			for _, a in { d.Attachment0, d.Attachment1 } do
				local owner = a:FindFirstAncestorWhichIsA("BasePart")
				if owner then
					joined[owner] = true
				end
			end
		end
	end
	for _, d in model:GetDescendants() do
		if d:IsA("BasePart") and d ~= model.PrimaryPart and not table.find(meshes, d :: any) and not joined[d] then
			add("warn", d, "loose", "nothing joins this part to the creature, so it stays behind when the creature moves or bends: hold it to a bone (CreatureRig.hold) or weld it to the root part")
		end
	end
	local controller = model:FindFirstChildOfClass("AnimationController")
	local humanoid = model:FindFirstChildOfClass("Humanoid")
	if not controller and not humanoid then
		add("error", model, "controller", "no AnimationController or Humanoid: nothing plays clips")
	elseif controller and not controller:FindFirstChildOfClass("Animator") then
		add("error", controller, "controller", "the AnimationController has no Animator")
	end
	local lines = {}
	for _, f in findings do
		table.insert(lines, `{string.upper(f.Severity)} {f.Rule}: {f.Detail} [{f.Path}]`)
	end
	local count = 0
	for _ in names do
		count += 1
	end
	table.insert(lines, 1, `{model:GetFullName()}: {#meshes} skinned mesh{if #meshes == 1 then "" else "es"}, {count} bones, {#findings} findings`)
	return findings, table.concat(lines, "\n")
end

return CreatureRig
