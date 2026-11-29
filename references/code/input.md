# Input: keys and bindings

Keys, mouse, gamepad and on-screen buttons. Where touch and gamepad controls go on screen: [controls.md](../ui/controls.md).

**Bind with `UserInputService` and `ContextActionService`** *(default)*. Roblox has a newer Input Action System and plans to deprecate the binding methods of `ContextActionService`; from experience, moving to it is not worth it ([below](#the-input-action-system)). A project already on it, or under server authority (`Workspace.AuthorityMode` `Server`, [coding.md](coding.md)), reads [input-actions.md](input-actions.md).

## Binding

- **Listen with `UserInputService`** (`InputBegan`, `InputEnded`) for the game's own keys, and skip input already taken (`gameProcessedEvent`: a press on the UI, or typing).
- **Number keys under the default Backpack are the exception:** keys 1-9 reach `UserInputService.InputBegan` with `gameProcessedEvent` true (the hotbar takes them), so a handler that skips processed input misses every number-key pick. For those keys, skip only while `UserInputService:GetFocusedTextBox()` returns a box.
- **Take a key away from everything else with `ContextActionService:BindActionAtPriority`** (closing a window, a menu button, a freeze): the function returns `Enum.ContextActionResult.Sink` to take the input or `Pass` to let it through. A sunk key reaches `InputBegan` with `gameProcessedEvent` true, so the listeners above skip it. Unbind when the state that needed it ends.

## Freezing input

For a cutscene or a forced lesson. The server's hold is the guarantee (walk speed and jump 0, damage refused: [cutscenes.md](../art/cutscenes.md)); the client's freeze swallows input meanwhile.

- **Bind one sink at high priority** over every `Enum.PlayerActions` item (forward, back, left, right, jump), plus any keys the scene must take, and unbind it when the scene ends: `BindActionAtPriority(name, sinkFunction, false, Enum.ContextActionPriority.High.Value, ...)`, its function returning `Enum.ContextActionResult.Sink`.
- **It also holds on character controls built on the Input Action System:** there, a sink over the `PlayerActions` items left the character 0.00 studs from where it stood with W held and Space pressed, with no jump (18 studs without it).

## Testing

Studio MCP's `user_keyboard_input` drives both services, its gamepad key codes too; what it cannot do (gamepad-only wording, touch): [play-input.md](play-input.md).

## The Input Action System

**Not worth migrating to, from experience** *(default)*: a trial in a Play client of its `InputContext`s and `InputAction`s found that they cannot take keys from the older services, while a `ContextActionService` sink takes keys from them, and that Studio's simulated gamepad codes do not fire them, so gamepad bindings need a test by hand. Only server authority and a project already on it need it.
