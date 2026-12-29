-- nd.lua: coloured terminal output and controls for nd (Navidrome), matching radio.lua.
local opts = require("mp.options")
local o = { playlist = "library", host = "alfdroid", shuffle = "yes" }
opts.read_options(o, "nd")

local COLOURS = { "8dd3c7", "bebada", "fb8072", "80b1d3", "fdb462", "b3de69", "fccde5", "bc80bd" }

local function rgb(hex, text, bold)
  local r, g, b = tonumber(hex:sub(1, 2), 16), tonumber(hex:sub(3, 4), 16), tonumber(hex:sub(5, 6), 16)
  return string.format("\27[%s38;2;%d;%d;%dm%s\27[0m", bold and "1;" or "", r, g, b, text)
end

local function dim(text) return "\27[2m" .. text .. "\27[0m" end

local function columns()
  return (mp.get_property_number("term-size/w", 80) or 80) - 1
end

local function clip(line, room)
  local out, w, k = {}, 0, 1
  while k <= #line do
    local esc = line:match("^\27%[[%d;?]*%a", k)
    if esc then
      out[#out + 1], k = esc, k + #esc
    else
      local ch = line:match("^[%z\1-\127\194-\244][\128-\191]*", k) or line:sub(k, k)
      if w + 1 > room then break end
      out[#out + 1], w, k = ch, w + 1, k + #ch
    end
  end
  return table.concat(out) .. "\27[0m"
end

local function say(line)
  io.write("\r\27[K" .. clip(line, columns()) .. "\n")
  io.flush()
end

local function fmt_time(sec)
  if not sec or sec < 0 then return "" end
  local s = math.floor(sec + 0.5)
  return string.format("%d:%02d", math.floor(s / 60), s % 60)
end

local header_done = false
local cur_title, cur_colour = "", COLOURS[1]
local modal = false
local menu_pos = 1

local function set_status()
  local label = clip(cur_title, math.max(10, columns() - 36))
  local r, g, b = tonumber(cur_colour:sub(1, 2), 16), tonumber(cur_colour:sub(3, 4), 16), tonumber(cur_colour:sub(5, 6), 16)
  mp.set_property("term-status-msg", string.format(
    "\27[38;2;%d;%d;%dm♪ %s\27[0m  ${?pause==yes:\27[38;2;253;180;98mpaused\27[0m  }\27[2m${time-pos} / ${duration}  ·  vol ${volume}%%\27[0m",
    r, g, b, label))
end

local function modal_off()
  if not modal then return end
  modal = false
  io.write("\27[?1049l")
  io.flush()
end

local function draw_menu()
  if not modal then return end
  local n = mp.get_property_number("playlist-count", 0)
  local playing = mp.get_property_number("playlist-pos-1", 1)
  local cols = columns()
  local rows = (mp.get_property_number("term-size/h", 24) or 24) - 2
  local start = math.max(1, math.min(menu_pos - math.floor(rows / 2), n - rows + 1))
  local stop = math.min(n, start + rows - 1)
  local out = { "\27[H" }
  for i = start, stop do
    local name = mp.get_property("playlist/" .. (i - 1) .. "/title") or "?"
    local mark = (i == menu_pos and rgb("b3de69", "►") or (i == playing and rgb("fdb462", "♪") or " "))
    local num = string.format("%2d", i)
    local line = mark .. " " .. rgb(COLOURS[(i - 1) % #COLOURS + 1], num .. "  " .. name)
    out[#out + 1] = clip(line, cols) .. "\27[K\n"
  end
  out[#out + 1] = clip(dim("↑/↓ or j/k move · Enter play · c or Esc close"), cols) .. "\27[K\n\27[J"
  io.write(table.concat(out))
  io.flush()
end

local function toggle_menu()
  if modal then
    modal_off()
    return
  end
  local n = mp.get_property_number("playlist-count", 0)
  if n == 0 then return end
  modal = true
  menu_pos = mp.get_property_number("playlist-pos-1", 1)
  io.write("\27[?1049h\27[2J")
  draw_menu()
end

local function move_menu(delta)
  if not modal then return end
  local n = mp.get_property_number("playlist-count", 1)
  menu_pos = ((menu_pos - 1 + delta) % n) + 1
  draw_menu()
end

local function play_selected()
  if not modal then return end
  local target = menu_pos - 1
  modal_off()
  mp.set_property("playlist-pos", target)
end

mp.add_key_binding("c", "tracks", toggle_menu)
mp.add_key_binding("ESC", "close-menu", modal_off)
mp.add_key_binding("j", "menu-down", function() move_menu(1) end)
mp.add_key_binding("k", "menu-up", function() move_menu(-1) end)
mp.add_key_binding("DOWN", "menu-down-arrow", function() move_menu(1) end)
mp.add_key_binding("UP", "menu-up-arrow", function() move_menu(-1) end)
mp.add_key_binding("ENTER", "menu-play", play_selected)

mp.add_key_binding("<", "track-prev", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  mp.set_property("playlist-pos", (mp.get_property_number("playlist-pos", 0) - 1) % n)
end)
mp.add_key_binding(">", "track-next", function()
  modal_off()
  local n = mp.get_property_number("playlist-count", 1)
  mp.set_property("playlist-pos", (mp.get_property_number("playlist-pos", 0) + 1) % n)
end)

mp.register_event("file-loaded", function()
  local pos = mp.get_property_number("playlist-pos-1", 1) or 1
  local count = mp.get_property_number("playlist-count", 1) or 1
  local artist = mp.get_property("metadata/by-key/artist") or mp.get_property("metadata/by-key/ARTIST") or ""
  local title = mp.get_property("metadata/by-key/title") or mp.get_property("metadata/by-key/TITLE") or ""
  local pl_title = mp.get_property("playlist/" .. (pos - 1) .. "/title") or ""
  local display = (artist ~= "" and title ~= "") and (artist .. " - " .. title)
                  or (pl_title ~= "" and pl_title)
                  or mp.get_property("media-title", "")
  local album = mp.get_property("metadata/by-key/album") or mp.get_property("metadata/by-key/ALBUM") or ""
  local dur = fmt_time(mp.get_property_number("duration"))
  local col = COLOURS[(pos - 1) % #COLOURS + 1]
  cur_title, cur_colour = display, col

  if not header_done then
    header_done = true
    local mode = o.shuffle == "yes" and "shuffle" or "in order"
    io.write("\27[2J\27[H")
    say(rgb("bebada", o.playlist, true) .. "  " .. dim(string.format("%d tracks · %s · %s", count, mode, o.host)))
    say(dim("space pause · ←/→ seek · </> prev/next · 9/0 vol · c tracks · q quit"))
    say(dim(string.rep("─", math.min(columns(), 68))))
  end

  if modal then
    draw_menu()
  else
    local when = os.date("%H:%M")
    local tail_parts = {}
    if album ~= "" then tail_parts[#tail_parts + 1] = album end
    if dur ~= "" then tail_parts[#tail_parts + 1] = dur end
    local tail = #tail_parts > 0 and ("  " .. dim(table.concat(tail_parts, " · "))) or ""
    say(dim(when .. "  " .. string.format("%2d/%d", pos, count) .. "  ") .. rgb(col, display) .. tail)
  end
  set_status()
end)

mp.observe_property("term-size/w", "number", function()
  if cur_title ~= "" then set_status() end
  if modal then draw_menu() end
end)

mp.register_event("shutdown", modal_off)
