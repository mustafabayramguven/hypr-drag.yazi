# hypr-drag.yazi

Drag files out of [Yazi](https://github.com/sxyazi/yazi) with the mouse on [Hyprland](https://hypr.land), in terminals that don't support the drag and drop protocol yet, such as [foot](https://codeberg.org/dnkl/foot).

You drag straight from the file list. There is no extra window to drag from.

> [!NOTE]
> Yazi already has [built-in drag and drop](https://yazi-rs.github.io/docs/dnd). If your terminal supports it (kitty, iTerm2), use that instead: you don't need this plugin.

## Requirements

- Linux with Hyprland
- Yazi v26.9.1 or later, with `"drag"` in [`mouse_events`](https://yazi-rs.github.io/docs/configuration/yazi#mgr.mouse_events) (it is there by default)
- Python 3.9 or later, no extra packages
- Pango and Cairo for the label (without them, dragging still works)

Tested with Hyprland 0.57.2, foot 1.28.0 and Yazi 26.9.1, dropping into Brave. Reports about other terminals and apps are welcome.

## Installation

```sh
ya pkg add mustafabayramguven/hypr-drag
```

Add this to your `~/.config/yazi/init.lua`:

```lua
require("hypr-drag"):setup()
```

## Usage

Hold a file with the left mouse button and drag it to another window. If the file is one of several selected files, all of them are dragged.

A label next to the cursor shows the file name, or the number of files.

## Options

These are the defaults. Colors must be `#rrggbb`.

```lua
require("hypr-drag"):setup {
	font   = "monospace 12", -- Pango font description
	label  = "%d files",     -- shown when dragging more than one file
	fg     = "#e6e6e6",
	bg     = "#1e1e1e",
	border = "#7aa2f7",
}
```

## How it works

When you start dragging a file, the plugin runs a small Python script, `assets/drag.py`. It connects to the compositor and starts a normal Wayland drag offering the files as `text/uri-list`.

The mouse button was pressed on the terminal's window, not on one the script owns, so the script has no valid serial for the `start_drag` request. Hyprland doesn't check the serial, which is why this works there. This isn't guaranteed: a future Hyprland version may start checking it, and compositors that do check it are expected to refuse the drag.

## Limitations

- Hyprland only. On other compositors the plugin does nothing.
- Files are always copied, never moved.
- Only local files can be dragged, and not over SSH.
- The label isn't scaled on HiDPI monitors.
- It only drags files out. It doesn't add dropping files into Yazi.

## AI disclosure

The code and this README were written with Claude Opus 5.6 (Claude Code), including the testing listed above.

## License

This plugin is MIT-licensed. For more information check the [LICENSE](LICENSE) file.
