# The Input Action System

For a project already on it, or one under server authority. Whether to move to it, and the default bindings: [input.md](input.md).

The newer way ([guide](https://create.roblox.com/docs/input/input-action-system)): an `InputContext` (with `Priority` and `Sink`) holds `InputAction`s, each with `InputBinding`s for keyboard, gamepad and touch (`UIButton` links an on-screen button). `ContextActionService`'s binding methods are planned for deprecation ([reference](https://create.roblox.com/docs/reference/engine/classes/ContextActionService)).

## Measured behaviour

With keyboard input:

- **Which character controls the place runs** decides the priorities. `Workspace.PlayerScriptsUseInputActionSystem` turns the default ones onto it, and scripts cannot read it ("lacking capability RobloxScript"): ask, or look for `InputContext`s under the PlayerModule in Play. In one place on it they were `CharacterContext` at priority 150 (movement, jump, abilities; no sink), `CameraContext` 100, `VehicleContext` 200 and `TransformerContext` 300 (both sinking). A new context has priority 1000 and no sink.
- **A sink takes only the keys its context binds, and only from lower priorities:** a freeze context with `Sink` at 3000 held the character at 0.00 studs, while the same sink at 100 let it walk 23 studs and at 150 (equal to `CharacterContext`) 14.
- **It stops only other actions:** under a sinking context at 3000, `InputBegan` still fired with `gameProcessedEvent` false and a `ContextActionService` binding still got W.
- **A `ContextActionService` sink runs first:** a binding on G that returned `Sink` silenced an action on G at priority 3000. The sign: an action that never fires while `InputBegan` shows the key processed. A key has one owner: never leave an old binding on a key given to an action.
- **Held keys:** disabling or destroying a context, or disabling an action, while its key is held fires `Released` and the state reads false at once. Enabling a context while the key is already held gives neither `Pressed` nor `Released`.
- **Continuous actions** (`Direction1D`, `Direction2D`, `Direction3D`): `StateChanged` fires only on a change, so poll `GetState()` each frame and multiply by the frame's time (guide).
- **A focused TextBox needs no guard:** typing fired no action.
- **A modified binding does not hide the plain one:** `PrimaryModifier` Left Shift with K, beside a plain K in the same context, fired both on Shift+K. With the combination in a higher context with `Sink`, Shift+L fired only the combination and L alone only the plain action.
- **An on-screen button fires both** the action (its `UIButton` binding) and the button's own `Activated`: handle the press in one of them.
- **Key hints:** `InputAction.PreferredBinding` is the binding for the current device (`DisplayName`, `DisplayImage`, refreshed on its property-changed signal); `InputActionLabel` does it without code (beta).
- **Testing:** `user_keyboard_input` fires actions from keyboard keys; its gamepad codes fired none (use Studio's Controller Emulator by hand). To drive handlers without a device, add a temporary `InputBinding` with `Type = Enum.InputBindingType.Scriptable` and call `Fire(true)`, then `Fire(false)`: it does not test the key mapping, a disabled context ignores it, and `Fire` on a normal binding errors.
