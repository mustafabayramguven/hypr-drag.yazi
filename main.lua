--- @since 26.9.1

local CONFIG = os.getenv("YAZI_CONFIG_HOME") or (os.getenv("XDG_CONFIG_HOME") or os.getenv("HOME") .. "/.config") .. "/yazi"
local HELPER = CONFIG .. "/plugins/hypr-drag.yazi/assets/drag.py"

local M = {}

-- All selected files if the held one is among them, otherwise just the held one.
local function dragged()
	local hovered = cx.active.current.hovered
	if not hovered then
		return {}
	end

	local held, paths, among = tostring(hovered.path), {}, false
	for _, f in pairs(cx.active.selected) do
		paths[#paths + 1] = tostring(f.path)
		among = among or paths[#paths] == held
	end
	return among and paths or { held }
end

function M:setup(opts)
	-- Needs Hyprland, and kitty already has the native drag and drop.
	if not os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or os.getenv("TERM") == "xterm-kitty" then
		return
	end

	opts = opts or {}
	local style = {
		"--font=" .. (opts.font or "monospace 12"),
		"--label=" .. (opts.label or "%d files"),
		"--fg=" .. (opts.fg or "#e6e6e6"),
		"--bg=" .. (opts.bg or "#1e1e1e"),
		"--border=" .. (opts.border or "#7aa2f7"),
	}

	local state = self
	local root_click, click, drag = Root.click, Current.click, Current.drag

	function Root:click(event, up)
		state.armed = false
		if up and state.child then -- released before the drag took over the pointer
			state.child:start_kill()
			state.child = nil
		end
		return root_click(self, event, up)
	end

	function Current:click(event, up)
		state.armed = not up and event.is_left and self._folder.window[event.y - self._area.y + 1] ~= nil
		return click(self, event, up)
	end

	function Current:drag(event)
		if event.type ~= "legacy" then
			return drag(self, event)
		elseif not state.armed then
			return
		end

		state.armed = false
		local paths = dragged()
		if #paths > 0 then
			state.child = Command("python3"):arg({ "-I", HELPER }):arg(style):arg("--"):arg(paths):spawn()
		end
	end
end

return M
