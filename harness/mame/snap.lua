local marks = {30, 60, 90}
local i = 1
local mem = manager.machine.devices[":maincpu"].spaces["program"]
_G.iie_sub = emu.add_machine_frame_notifier(function()
  local t = manager.machine.time.seconds
  if marks[i] and t >= marks[i] then
    print(string.format("t=%d MMU32Bit=%d", marks[i], mem:read_u8(0xcb2)))
    manager.machine.video:snapshot()
    i = i + 1
    if not marks[i] then manager.machine:exit() end
  end
end)
