--@use CreatureRig
-- Run through studio_mcp.py in Edit mode. Builds its own bundle (a 12-triangle box on three bones), previews it, and destroys
-- everything it made.
-- selene: allow(undefined_variable)
local Rig = CreatureRig
local EncodingService = game:GetService("EncodingService")
local HttpService = game:GetService("HttpService")
local temporary = {}
local results = {}
local function own(item)
	table.insert(temporary, item)
	return item
end
local function check(ok, label)
	assert(ok, label)
	table.insert(results, label)
end
local function packed(b: buffer)
	return { B = buffer.tostring(EncodingService:Base64Encode(b)) }
end
local function near(a: Vector3, b: Vector3, tol: number?): boolean
	return (a - b).Magnitude < (tol or 1e-3)
end
local function has(text: string, rule: string): boolean
	return string.find(text, " " .. rule .. ": ", 1, true) ~= nil
end

-- A box 1 wide, 2 tall, 3 long about its own centre, facing -Z; its front half follows Head, the rest Body.
local HALF = Vector3.new(0.5, 1, 1.5)
local function bundle(name: string)
	local corners = {
		Vector3.new(-1, -1, -1), Vector3.new(1, -1, -1), Vector3.new(1, 1, -1), Vector3.new(-1, 1, -1),
		Vector3.new(-1, -1, 1), Vector3.new(1, -1, 1), Vector3.new(1, 1, 1), Vector3.new(-1, 1, 1),
	}
	local faces = { 0, 3, 2, 0, 2, 1, 4, 5, 6, 4, 6, 7, 0, 4, 7, 0, 7, 3, 1, 2, 6, 1, 6, 5, 0, 1, 5, 0, 5, 4, 3, 7, 6, 3, 6, 2 }
	local p, n, uv = buffer.create(8 * 12), buffer.create(8 * 3), buffer.create(8 * 4)
	local bi, bw = buffer.create(8 * 4), buffer.create(8 * 4)
	for i, c in corners do
		local at = (i - 1)
		buffer.writef32(p, at * 12, c.X * HALF.X)
		buffer.writef32(p, at * 12 + 4, c.Y * HALF.Y)
		buffer.writef32(p, at * 12 + 8, c.Z * HALF.Z)
		local unit = c.Unit
		buffer.writei8(n, at * 3, math.round(unit.X * 127))
		buffer.writei8(n, at * 3 + 1, math.round(unit.Y * 127))
		buffer.writei8(n, at * 3 + 2, math.round(unit.Z * 127))
		buffer.writeu16(uv, at * 4, if c.X > 0 then 65535 else 0)
		buffer.writeu16(uv, at * 4 + 2, if c.Y > 0 then 65535 else 0)
		buffer.writeu8(bi, at * 4, if c.Z < 0 then 2 else 1) -- 0-based: Root, Body, Head
		buffer.writeu8(bw, at * 4, 255)
	end
	local f = buffer.create(#faces * 2)
	for i, index in faces do
		buffer.writeu16(f, (i - 1) * 2, index)
	end
	return {
		Name = name, Vertices = 8, Faces = 12, Size = { 1, 2, 3 }, Centre = { 0, 1, 0 }, Floor = 0,
		P = packed(p), N = packed(n), UV = packed(uv), F = packed(f), BI = packed(bi), BW = packed(bw),
		Bones = {
			{ Name = "Root", Parent = 0, Head = { 0, -1, 0 }, Weighted = false },
			{ Name = "Body", Parent = 1, Head = { 0, 0, 0.5 }, Weighted = true },
			{ Name = "Head", Parent = 2, Head = { 0, 0.5, -1.2 }, Weighted = true },
		},
	}
end
local function pixels(w: number, h: number, shade: number)
	local b = buffer.create(w * h * 4)
	for i = 0, w * h - 1 do
		buffer.writeu8(b, i * 4, shade)
		buffer.writeu8(b, i * 4 + 1, (i * 37) % 256)
		buffer.writeu8(b, i * 4 + 2, 40)
		buffer.writeu8(b, i * 4 + 3, 255)
	end
	return b
end

local ok, failure = pcall(function()
	local folder = own(Instance.new("Folder"))
	folder.Name = "__CreatureRigSpec"
	folder.Parent = workspace
	local at = Vector3.new(0, 50, 0)
	local expect = { Bones = { "Body", "Head" }, Height = 2, Triangles = 12 }

	-- preview: a skinned MeshPart with its bones, standing on `At`
	local model = Rig.preview(bundle("SpecPet"), { Parent = folder, At = at })
	local mesh = model:FindFirstChildWhichIsA("MeshPart") :: MeshPart
	check(model.Parent == folder and model:GetAttribute("CreaturePreview") == true and mesh ~= nil, "preview: a model marked as a preview, holding one MeshPart")
	check(near(mesh.Size, Vector3.new(1, 2, 3), 0.01) and math.abs(mesh.Position.Y - 1 - at.Y) < 0.01, "preview: the mesh is its built size and stands on At")
	local rootBone = mesh:FindFirstChild("Root") :: Bone
	local body = rootBone and rootBone:FindFirstChild("Body") :: Bone
	local head = body and body:FindFirstChild("Head") :: Bone
	check(rootBone ~= nil and body ~= nil and head ~= nil and rootBone:IsA("Bone") and head:IsA("Bone"), "preview: the bones keep their tree")
	check(near(rootBone.WorldPosition, at) and near(head.WorldPosition, at + Vector3.new(0, 1.5, -1.2)), "preview: each bone's joint is where it was built")
	check(mesh.DoubleSided and mesh.MeshContent.Object ~= nil, "preview: both sides drawn, the mesh an EditableMesh")

	-- before setup the audit says what is missing
	local _, bare = Rig.audit(model, expect)
	check(has(bare, "root") and has(bare, "controller") and has(bare, "texture"), "audit: a bare preview lacks its root part, its controller and its texture")

	-- paint: the colour map, whole and in bands
	Rig.paint(model, { W = 2, H = 4, B = buffer.tostring(EncodingService:Base64Encode(pixels(2, 4, 200))) })
	local image = mesh.TextureContent.Object :: EditableImage
	check(image ~= nil and image.Size == Vector2.new(2, 4), "paint: the map becomes the part's own texture")
	local band = pixels(2, 2, 90)
	Rig.paint(model, { W = 2, H = 4, Y = 2, Rows = 2, B = buffer.tostring(EncodingService:Base64Encode(band)) })
	local read = image:ReadPixelsBuffer(Vector2.new(0, 0), Vector2.new(2, 4))
	check(buffer.readu8(read, 0) == 200 and buffer.readu8(read, 2 * 2 * 4) == 90 and buffer.readu8(read, 3 * 2 * 4 + 4) == 90, "paint: a band of rows lands on its rows only")

	-- setup: the clean rig, and again
	local did = Rig.setup(model)
	local root = model.PrimaryPart :: BasePart
	check(root ~= nil and root.Name == "RootPart" and root.Anchored and root.Transparency == 1 and root.CanCollide, "setup: an invisible anchored RootPart is the PrimaryPart")
	check(near(root.Size, Vector3.new(1, 2, 3), 0.01) and near(model:GetPivot().Position, at, 0.01), "setup: the box is the body's, the pivot on the floor under it")
	check(near(root.CFrame.LookVector, -Vector3.zAxis), "setup: the root faces the way the creature does")
	local motor = root:FindFirstChildWhichIsA("Motor6D") :: Motor6D
	check(motor ~= nil and motor.Part0 == root and motor.Part1 == mesh and not mesh.Anchored, "setup: a Motor6D holds the mesh to the root")
	check(not mesh.CanCollide and not mesh.CanTouch and not mesh.CanQuery and mesh.Massless, "setup: the mesh is out of physics")
	local controller = model:FindFirstChildOfClass("AnimationController") :: AnimationController
	check(controller ~= nil and controller:FindFirstChildOfClass("Animator") ~= nil and string.find(did, "AnimationController", 1, true) ~= nil, "setup: an AnimationController with its Animator")
	local findings, text = Rig.audit(model, expect)
	check(#findings == 0, "audit: a set-up preview has no findings (" .. text .. ")")
	local where = mesh.CFrame
	Rig.setup(model)
	local motors, roots = 0, 0
	for _, d in model:GetDescendants() do
		motors += if d:IsA("Motor6D") then 1 else 0
		roots += if d.Name == "RootPart" then 1 else 0
	end
	check(motors == 1 and roots == 1 and near(mesh.CFrame.Position, where.Position) and #(Rig.audit(model, expect)) == 0, "setup: a second run changes nothing")
	motor = root:FindFirstChildWhichIsA("Motor6D") :: Motor6D -- setup makes the joint again

	-- moved by its pivot, the creature stands where it is put
	model:PivotTo(CFrame.new(10, 60, -5))
	check(near(mesh.Position, Vector3.new(10, 61, -5), 0.01) and near(head.WorldPosition, Vector3.new(10, 61.5, -6.2), 0.01), "setup: PivotTo stands the creature on the point")
	model:PivotTo(CFrame.new(at))

	-- each rule, caught and cleared
	local function caught(rule: string, with: { [string]: any }?): boolean
		local _, report = Rig.audit(model, with or expect)
		return has(report, rule)
	end
	mesh.CanCollide = true
	check(caught("collide"), "audit: a colliding skinned mesh")
	mesh.CanCollide = false
	motor.Parent = nil
	check(caught("joint"), "audit: no Motor6D to the root")
	motor.Parent = root
	mesh.Anchored = true
	check(caught("anchored"), "audit: the mesh anchored on its own")
	mesh.Anchored = false
	local offset = root.PivotOffset
	root.PivotOffset = CFrame.new(0, 0.5, 0)
	check(caught("pivot"), "audit: a pivot off the feet")
	root.PivotOffset = offset
	local animator = controller:FindFirstChildOfClass("Animator") :: Animator
	animator.Parent = nil
	check(caught("controller"), "audit: an AnimationController with no Animator")
	animator.Parent = controller
	check(caught("scale", { Height = 4 }), "audit: a height off what was built")
	check(caught("triangles", { Triangles = 100 }), "audit: a triangle count off what was built")
	check(caught("bones", { Bones = { "Body", "Tail" } }), "audit: a bone the bundle weights is missing")
	local twin = Instance.new("Bone")
	twin.Name = "Head"
	twin.Parent = rootBone
	check(caught("bones"), "audit: two bones share a name")
	twin:Destroy()
	local asPart = Instance.new("Part")
	asPart.Name = "Head"
	asPart.Parent = model
	local joint = Instance.new("Motor6D")
	joint.Part0, joint.Part1 = root, asPart
	joint.Parent = root
	check(caught("motor"), "audit: a bone's name on a jointed part")
	asPart:Destroy()
	joint:Destroy()
	local rigid = own(Instance.new("Model"))
	Instance.new("Part").Parent = rigid
	rigid.Parent = folder
	local _, rigidText = Rig.audit(rigid)
	check(has(rigidText, "skinned"), "audit: a model with no skinned mesh")
	check(#(Rig.audit(model, expect)) == 0, "audit: clean again once each fault is undone")

	-- hold: a rigid part on a bone, where it stands
	local dome = Instance.new("Part")
	dome.Name = "Dome"
	dome.Size = Vector3.new(0.6, 0.6, 0.6)
	dome.Anchored = true
	dome.CFrame = CFrame.new(head.WorldPosition + Vector3.new(0, 0.4, 0)) * CFrame.Angles(0, math.rad(30), 0)
	dome.Parent = model
	check(caught("loose"), "audit: a part nothing joins to the creature")
	local stood = dome.CFrame
	local constraint = Rig.hold(model, dome, "Head")
	local grip = dome:FindFirstChild("CreatureHold") :: Attachment
	check(constraint:IsA("RigidConstraint") and constraint.Attachment0 == head and constraint.Attachment1 == grip, "hold: a RigidConstraint from the bone to the part's attachment")
	check(near(grip.WorldPosition, head.WorldPosition) and near(dome.Position, stood.Position), "hold: the attachment sits on the bone and the part stays where it stood")
	check(not dome.Anchored and not dome.CanCollide and dome.Massless and dome.Parent == model, "hold: the part is out of physics, inside the model")
	Rig.hold(model, dome, "Head")
	local constraints, grips = 0, 0
	for _, d in dome:GetChildren() do
		constraints += if d:IsA("RigidConstraint") then 1 else 0
		grips += if d:IsA("Attachment") then 1 else 0
	end
	check(constraints == 1 and grips == 1, "hold: a second run leaves one constraint and one attachment")
	check(not caught("loose") and #(Rig.audit(model, expect)) == 0, "audit: a held part is not loose")
	check(not pcall(Rig.hold, model, dome, "Tail"), "hold: a bone the rig lacks is refused")
	check(not pcall(Rig.hold, model, mesh, "Head") and not pcall(Rig.hold, model, root, "Head"), "hold: the creature's own mesh and root are refused")
	dome:Destroy()

	-- a bundle's shell: a rigid part in its own colour and material, held on its bone
	local glassy = bundle("SpecGlass")
	local sp, sn, sf = buffer.create(4 * 12), buffer.create(4 * 3), buffer.create(4 * 3 * 2)
	for i, c in { Vector3.new(0.4, -0.3, -0.3), Vector3.new(-0.4, -0.3, -0.3), Vector3.new(0, 0.3, -0.3), Vector3.new(0, 0, 0.3) } do
		buffer.writef32(sp, (i - 1) * 12, c.X)
		buffer.writef32(sp, (i - 1) * 12 + 4, c.Y)
		buffer.writef32(sp, (i - 1) * 12 + 8, c.Z)
		buffer.writei8(sn, (i - 1) * 3, math.round(c.Unit.X * 127))
		buffer.writei8(sn, (i - 1) * 3 + 1, math.round(c.Unit.Y * 127))
		buffer.writei8(sn, (i - 1) * 3 + 2, math.round(c.Unit.Z * 127))
	end
	for i, index in { 0, 2, 1, 0, 1, 3, 1, 2, 3, 2, 0, 3 } do
		buffer.writeu16(sf, (i - 1) * 2, index)
	end
	glassy.Shells = {
		{ Name = "Visor", Bone = "Head", Color = { 198, 226, 205 }, Transparency = 0.65, Material = "Glass", Vertices = 4, Faces = 4,
			At = { 0, 0.6, -1.6 }, P = packed(sp), N = packed(sn), F = packed(sf) },
		{ Name = "Orb", Bone = "Body", Color = { 255, 200, 40 }, Transparency = 0, Material = "NoSuchMaterial", Vertices = 4, Faces = 4,
			At = { 0, 1.4, 0.5 }, P = packed(sp), N = packed(sn), F = packed(sf) },
	}
	local glass = Rig.preview(glassy, { Parent = folder, At = at + Vector3.new(16, 0, 0) })
	local glassMesh = glass:FindFirstChild("SpecGlass") :: MeshPart
	local visor, orb = glass:FindFirstChild("Visor") :: MeshPart, glass:FindFirstChild("Orb") :: MeshPart
	check(visor ~= nil and orb ~= nil and visor:IsA("MeshPart") and visor.Parent == glass, "preview: each shell is a MeshPart of its own in the model")
	check(near(visor.Position, glassMesh.Position + Vector3.new(0, 0.6, -1.6), 0.01) and near(visor.Size, Vector3.new(0.8, 0.6, 0.6), 0.01),
		"preview: a shell stands where its At puts it from the creature's middle, at its built size")
	check(math.abs(visor.Transparency - 0.65) < 1e-4 and visor.Material == Enum.Material.Glass and visor.Color == Color3.fromRGB(198, 226, 205) and visor.DoubleSided,
		"preview: a shell takes its colour, transparency and material")
	check(orb.Material == Enum.Material.Glass and orb.Transparency == 0, "preview: a material Roblox does not have falls back to Glass")
	local visorGrip = visor:FindFirstChildWhichIsA("RigidConstraint") :: RigidConstraint
	local headBone = glassMesh:FindFirstChild("Head", true) :: Bone
	check(visorGrip ~= nil and visorGrip.Attachment0 == headBone and not visor.Anchored and not visor.CanCollide, "preview: a shell is held on its bone, out of physics")
	Rig.setup(glass)
	local glassFindings, glassText = Rig.audit(glass, { Bones = { "Body", "Head" }, Height = 2, Triangles = 12 })
	check(#glassFindings == 1 and has(glassText, "texture"), "audit: shells are neither loose nor counted in the creature's triangles (" .. glassText .. ")")

	-- options
	local second = Rig.preview(bundle("SpecTwo"), { Parent = folder, At = at + Vector3.new(8, 0, 0), Name = "Other" })
	check(second.Name == "Other", "preview: Name names the model")
	Rig.setup(second, { Anchored = false, Collide = false, Collider = Vector3.new(2, 4, 2), DoubleSided = false, Root = "Base" })
	local base = second.PrimaryPart :: BasePart
	local otherMesh = second:FindFirstChildWhichIsA("MeshPart") :: MeshPart
	check(base.Name == "Base" and not base.Anchored and not base.CanCollide and near(base.Size, Vector3.new(2, 4, 2)), "setup: Root, Anchored, Collide and Collider are taken")
	check(not otherMesh.DoubleSided and near(second:GetPivot().Position, at + Vector3.new(8, 0, 0), 0.01), "setup: DoubleSided off when asked; a taller collider still stands on the floor")
	base.Anchored = true
	check(not pcall(Rig.setup, second, { Root = "Body" }), "setup: a root part named like a bone is refused")

	-- a creature that faces another way: the box follows its front
	local third = Rig.preview(bundle("SpecThree"), { Parent = folder, At = at + Vector3.new(-8, 0, 0) })
	local turned = third:FindFirstChildWhichIsA("MeshPart") :: MeshPart
	turned.CFrame = CFrame.new(turned.Position) * CFrame.Angles(0, math.rad(-90), 0) -- now faces +X
	Rig.setup(third, { Front = Vector3.xAxis })
	local side = third.PrimaryPart :: BasePart
	check(near(side.CFrame.LookVector, Vector3.xAxis) and near(side.Size, Vector3.new(1, 2, 3), 0.01), "setup: Front turns the root, its length still along the creature")
	check(near(third:GetPivot().Position, at + Vector3.new(-8, 0, 0), 0.01) and #(Rig.audit(third, expect)) == 1, "setup: the turned creature's pivot is under it (only its texture is missing)")
	check(not pcall(Rig.setup, third, { Front = Vector3.yAxis }), "setup: a Front straight up is refused")

	-- maps: ids onto the mesh
	local said = Rig.maps(model, { Color = "rbxassetid://1" })
	check(mesh.TextureID == "rbxassetid://1" and mesh:FindFirstChildOfClass("SurfaceAppearance") == nil and string.find(said, "TextureID", 1, true) ~= nil, "maps: colour alone goes on TextureID")
	Rig.maps(model, { Color = "rbxassetid://1", Rough = "rbxassetid://2", Glow = "rbxassetid://3" })
	Rig.maps(model, { Color = "rbxassetid://1", Rough = "rbxassetid://2", Glow = "rbxassetid://3" })
	local surfaces = 0
	for _, d in mesh:GetChildren() do
		surfaces += if d:IsA("SurfaceAppearance") then 1 else 0
	end
	local surface = mesh:FindFirstChildOfClass("SurfaceAppearance") :: SurfaceAppearance
	check(surfaces == 1 and surface.ColorMap == "rbxassetid://1" and surface.RoughnessMap == "rbxassetid://2", "maps: any other map makes one SurfaceAppearance, replaced on a second run")
	check(surface.EmissiveMaskContent.Uri == "rbxassetid://3", "maps: Glow is the emissive mask")

	-- publishing: everything short of an upload. A map is staged in bands, and nothing goes up without an owner, a staged
	-- map or a preview's own mesh.
	local ServerStorage = game:GetService("ServerStorage")
	local stale = ServerStorage:FindFirstChild("__CreaturePublish")
	if stale then
		stale:Destroy()
	end
	local top, bottom = packed(pixels(4, 2, 200)).B, packed(pixels(4, 1, 40)).B
	Rig.stage("Color", { W = 4, H = 3, Y = 0, Rows = 2, B = top })
	Rig.stage("Color", { W = 4, H = 3, Y = 2, Rows = 1, B = bottom })
	local stageFolder = own(ServerStorage:FindFirstChild("__CreaturePublish") :: Instance)
	local held = stageFolder:FindFirstChild("Color") :: ImageLabel
	local staged = held.ImageContent.Object :: EditableImage
	local kept = staged:ReadPixelsBuffer(Vector2.zero, staged.Size)
	check(staged.Size == Vector2.new(4, 3) and buffer.readu8(kept, 0) == 200 and buffer.readu8(kept, 2 * 4 * 4) == 40 and not stageFolder.Archivable, "stage: a map's bands fill one image, kept out of the saved place")
	check(not pcall(Rig.stage, "Normal", { W = 2048, H = 4, B = top }), "stage: a map over 1,024 pixels a side is refused")
	local okOwner, whyOwner = pcall(Rig.publishMap, "Color", "SpecColour", { Id = 0 })
	check(not okOwner and string.find(tostring(whyOwner), "name the owner", 1, true) ~= nil and stageFolder:FindFirstChild("Color") ~= nil, "publishMap: no owner, no upload, and the staged map stays")
	local okSlot, whySlot = pcall(Rig.publishMap, "Rough", "SpecRough", { Id = 1 })
	check(not okSlot and string.find(tostring(whySlot), "no map is staged as Rough", 1, true) ~= nil, "publishMap: a slot nothing was staged in is refused")
	local okPart, whyPart = pcall(Rig.publishMesh, model, "Nothing", "Spec", { Id = 1 })
	check(not okPart and string.find(tostring(whyPart), "has no MeshPart named Nothing", 1, true) ~= nil, "publishMesh: an unknown part is refused")
	local plain = own(Instance.new("Model"))
	plain.Name = "SpecPlain"
	local blank = Instance.new("MeshPart")
	blank.Name = "Bare"
	blank.Parent = plain
	plain.Parent = folder
	local okBare, whyBare = pcall(Rig.publishMesh, plain, "Bare", "Spec", { Id = 1 })
	check(not okBare and string.find(tostring(whyBare), "holds no EditableMesh", 1, true) ~= nil, "publishMesh: a part that is not a preview's is refused before any upload")
	local okNone, whyNone = pcall(Rig.adopt, plain, { Missing = 1 }, nil, 0)
	check(not okNone and string.find(tostring(whyNone), "has no MeshPart named Missing", 1, true) ~= nil, "adopt: a part the model lacks is refused")

	-- adopt with no mesh to take uploads nothing: the maps go on, and the model stops being a preview only on the last call
	Rig.stage("Rough", { W = 4, H = 3, B = packed(pixels(4, 3, 10)).B })
	local saidMore = Rig.adopt(model, {}, { Color = "rbxassetid://1" }, 0, true)
	check(model:GetAttribute("CreaturePreview") == true and mesh.TextureID == "rbxassetid://1" and ServerStorage:FindFirstChild("__CreaturePublish") ~= nil and string.find(saidMore, "TextureID", 1, true) ~= nil,
		"adopt: with more to come the model stays a preview and what is staged stays")
	Rig.adopt(model, {}, { Color = "rbxassetid://1", Rough = "rbxassetid://2" }, 0)
	local worn = mesh:FindFirstChildOfClass("SurfaceAppearance") :: SurfaceAppearance
	check(model:GetAttribute("CreaturePreview") == nil and mesh.TextureID == "" and worn.ColorMap == "rbxassetid://1" and worn.RoughnessMap == "rbxassetid://2" and ServerStorage:FindFirstChild("__CreaturePublish") == nil,
		"adopt: the last call puts the maps on, ends the preview and clears what was staged")
end)
for _, item in temporary do
	item:Destroy()
end
assert(ok, tostring(failure) .. "; checks completed: " .. table.concat(results, ", "))
return HttpService:JSONEncode({ passed = #results, checks = results })
