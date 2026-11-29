-- TEMPORARY diagnostic (2026-11-28, sun/exposure investigation, research/sn1/lighting.md "SN2 test: SN1 sun and fixed exposure").
-- Verbs (registered in main.lua, all in-memory only, nothing saved):
--   tod <HH:MM>          set the SN2 time of day with SN2CheatManager:SetTimeOfDay and freeze it (SN2CheatManager:FreezeTime, once). Logs SUNSET lines.
--   sunread <label>      read-only: sky TimeOfDay, hour/min, sun component rotation, elevation/azimuth, intensity. Log: SUNREAD <label> k=v ...
--   ppx <k=v ...|off>    pawn BasePostProcess (unbound, priority 100 > the SN2_ExposurePPV 10 and the sky PP -1000) overrides:
--                        ev=<EV> fixed exposure (min = max = EV, bias 0), bias=<x>, ind=<x> IndirectLightingIntensity, off = disable again.
--                        Log: PPX ...
local P = function(s) log("SUNDIAG " .. MODE .. " " .. s) end

local function num(x) local n = tonumber(x); return n end

local function sky()
    for _, a in ipairs(findAll("BP_UWESky_C")) do if isValid(a) then return a end end
    return nil
end

local function cheat()
    local cm = nil
    pcall(function() local c = FindFirstOf("SN2CheatManager"); if isValid(c) then cm = c end end)
    if not cm then pcall(function() local c = getPC().CheatManager; if isValid(c) then cm = c end end) end
    return cm
end

local function fmt(x) return type(x) == "number" and string.format("%.4f", x) or tostring(x) end

local function sunread(label)
    local a = sky()
    if not a then P("no BP_UWESky_C"); return false, "no sky" end
    local parts = {}
    local function add(k, v) parts[#parts + 1] = k .. "=" .. fmt(v) end
    pcall(function() add("TimeOfDay", a.TimeOfDay) end)
    pcall(function() add("NormDaylight", a.NormalizedDaylight) end)
    for _, c in ipairs(findAll("UWETimeOfDayComponent")) do
        pcall(function() add("frac", c:GetTimeOfDayFraction()) end)
        pcall(function() local t = c:GetTimeOfDay(); add("hh", t.Hour); add("mm", t.Minute) end)
        pcall(function() add("WorldTimeAtTimeFrozen", c.WorldTimeAtTimeFrozen) end)
        break
    end
    local sun = nil
    pcall(function() sun = a.SunLightComponent end)
    if sun then
        pcall(function()
            local r = sun:K2_GetComponentRotation()
            local p, y = math.rad(r.Pitch), math.rad(r.Yaw)
            local fx, fy, fz = math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)
            add("pitch", r.Pitch); add("yaw", r.Yaw); add("roll", r.Roll)
            add("elev", math.deg(math.asin(-fz)))          -- elevation of the sun above the horizon (light points down)
            add("az", math.deg(math.atan(-fy, -fx)))       -- UE yaw of the direction TO the sun
        end)
        pcall(function() add("Intensity", sun.Intensity) end)
        pcall(function() local c = sun.LightColor; add("R", c.R); add("G", c.G); add("B", c.B) end)
        pcall(function() add("Temp", sun.Temperature) end)
    end
    local line = "SUNREAD " .. label .. " " .. table.concat(parts, " ")
    log(line)
    return true, line:sub(1, 200)
end

if MODE == "sunread" then
    return sunread((ARGS ~= "" and ARGS) or "x")
end

if MODE == "tod" then
    local cm = cheat()
    if not cm then P("no SN2CheatManager"); return false, "no cheat manager" end
    local hhmm = ARGS:match("^(%d%d?:%d%d)")
    if not hhmm then return false, "usage: tod HH:MM" end
    local ok, err = pcall(function() cm:SetTimeOfDay(hhmm) end)
    P("SetTimeOfDay " .. hhmm .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err))
    if not ok then return false, "SetTimeOfDay failed" end
    if not verbs._sundiagFrozen then
        local ok2, err2 = pcall(function() cm:FreezeTime() end)
        P("FreezeTime ok=" .. tostring(ok2) .. " " .. tostring(ok2 and "" or err2))
        if ok2 then verbs._sundiagFrozen = true end
    end
    return true, "set " .. hhmm
end

if MODE == "sunrot" then
    -- sunrot <elev_deg> [az_ud]: in-memory rotate the sky's SunLightComponent so the sun is <elev> above the horizon (keeps the current yaw unless
    -- a yaw in UE degrees is given). SN2's own arc peaks at 51.3 deg (12:00); SN1 shots are at 68-85 deg. Read back with sunread (the sky BP may rewrite it).
    local a = sky()
    local sun = a and a.SunLightComponent
    if not sun then return false, "no sun" end
    local e, y = ARGS:match("^(%-?[%d%.]+)%s*(%-?[%d%.]*)")
    e = tonumber(e)
    if not e then return false, "usage: sunrot <elev> [yaw]" end
    local r = sun:K2_GetComponentRotation()
    local yaw = tonumber(y) or r.Yaw
    local ok, err = pcall(function() sun:K2_SetWorldRotation({ Pitch = -e, Yaw = yaw, Roll = 0 }, false, {}, false) end)
    P("set elev=" .. e .. " yaw=" .. yaw .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err))
    return ok, "sunrot elev=" .. e
end

if MODE == "ppx" then
    local c = nil
    for _, x in ipairs(findAll("PostProcessComponent")) do
        if nameOf(x) == "BasePostProcess" then c = x; break end
    end
    if not c then P("no BasePostProcess"); return false, "no BasePostProcess" end
    if ARGS:match("^off") then
        c.bEnabled = false
        P("off")
        return true, "off"
    end
    local kv = {}
    for k, v in ARGS:gmatch("(%a+)=([%-%d%.]+)") do kv[k] = num(v) end
    c.bEnabled = true
    c.bUnbound = true
    c.Priority = 100
    c.BlendWeight = 1.0
    local s = c.Settings
    if kv.ev then
        s.bOverride_AutoExposureMinBrightness = true; s.AutoExposureMinBrightness = kv.ev
        s.bOverride_AutoExposureMaxBrightness = true; s.AutoExposureMaxBrightness = kv.ev
        s.bOverride_AutoExposureBias = true; s.AutoExposureBias = kv.bias or 0.0
    elseif kv.bias then
        s.bOverride_AutoExposureBias = true; s.AutoExposureBias = kv.bias
    end
    if kv.ind then
        s.bOverride_IndirectLightingIntensity = true; s.IndirectLightingIntensity = kv.ind
    end
    local function rb(n) local v = "?"; pcall(function() v = tostring(c.Settings[n]) end); return n .. "=" .. v end
    P("applied " .. ARGS .. " | enabled=" .. tostring(c.bEnabled) .. " unbound=" .. tostring(c.bUnbound) .. " prio=" .. tostring(c.Priority) .. " "
        .. rb("AutoExposureMinBrightness") .. " " .. rb("AutoExposureMaxBrightness") .. " " .. rb("AutoExposureBias") .. " " .. rb("IndirectLightingIntensity")
        .. " " .. rb("bOverride_IndirectLightingIntensity"))
    return true, "applied " .. ARGS
end

return false, "unknown mode " .. tostring(MODE)
