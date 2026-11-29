-- TEMPORARY diagnostic (2026-11-28, sun/sky underwater attenuation, research/features/sn2_water_lighting.md "Test plan"). In-memory only.
-- Verbs (registered in main.lua; MODE = verb name):
--   wls_read [label]            log WaterLightSettings of every ocean region (BP_UWEOceanBiomeRegionActor_C) + the tracker's volumes (order = slot). Lines: WLS ...
--   wls_set <r,g,b> <r,g,b>     write BiomeExtinction (1st) and BiomeExtinctionSkylight (2nd) on the component struct, read back at once and again after 3 s.
--                               "orig" = restore the values saved at the first wls_read/wls_set of this run.
--   fogab [off|density0|voloff|on] sky ExponentialHeightFog: off = volumetric off + FogDensity 0; density0 = density 0 only; voloff = volumetric off only; on = restore.
--   fogread [label]             log the sky fog component's fog properties (FOG lines)
local P = function(s) log("WLS " .. MODE .. " " .. s) end
local FIELDS = { "BiomeExtinctionScaleDirectionalLight", "BiomeExtinctionScaleSkylight", "DirectionalLightAngleBias", "StartDepthBiasDirectionalLight",
    "StartDepthBiasSkylight", "BiomeNeutralStrengthNear", "BiomeNeutralStrengthFar", "BiomeBlendDistance", "WaterFogDistance", "WaterFogOpacityWeight" }
local COLS = { "BiomeExtinction", "BiomeExtinctionSkylight", "BiomeNeutralColor", "BiomeAlbedo" }

local function col(c)
    if c == nil then return "?" end
    local r, g, b = nil, nil, nil
    pcall(function() r, g, b = c.R, c.G, c.B end)
    if type(r) ~= "number" then pcall(function() r, g, b = c.X, c.Y, c.Z end) end
    if type(r) ~= "number" then return "?" end
    return string.format("(%.4f,%.4f,%.4f)", r, g, b)
end

local function regions(all)
    local out, seen = {}, {}
    local classes = { "BP_UWEOceanBiomeRegionActor_C" }
    if all then classes[2] = "BP_UWEWaterBiomeRegionActor_C" end
    for _, cn in ipairs(classes) do
        for _, a in ipairs(findAll(cn)) do
            local n = nameOf(a)
            if not seen[n] then seen[n] = true; out[#out + 1] = a end
        end
    end
    return out
end

local function pawnPos()
    local s = "?"
    pcall(function() s = fmtV(getPawn(getPC()):K2_GetActorLocation()) end)
    return s
end

local function dump(tag, all)
    local rs = regions(all)
    P(tag .. " pawn=(" .. pawnPos() .. ") oceanRegions=" .. #rs)
    for _, a in ipairs(rs) do
        local w = nil
        pcall(function() w = a.BiomeVolumeComponent.WaterLightSettings end)
        if not w then
            P(tag .. " " .. nameOf(a) .. " no WaterLightSettings")
        else
            local parts = {}
            for _, k in ipairs(COLS) do parts[#parts + 1] = k .. "=" .. col(try(function() return w[k] end)) end
            for _, k in ipairs(FIELDS) do
                local v = try(function() return w[k] end)
                parts[#parts + 1] = k .. "=" .. (type(v) == "number" and string.format("%.4f", v) or str(v))
            end
            local loc = "?"
            pcall(function() loc = fmtV(a:K2_GetActorLocation()) end)
            P(tag .. " " .. nameOf(a) .. " loc=(" .. loc .. ") " .. table.concat(parts, " "))
        end
    end
end

local function tracker()
    for _, s in ipairs(findAll("UWEBiomeTrackerSubsystem")) do
        local n = 0
        pcall(function() n = s.Volumes:GetArrayNum() end)
        local names = {}
        for i = 1, n do
            pcall(function()
                local v = s.Volumes[i]
                local o = v:GetOwner()
                names[#names + 1] = i .. "=" .. nameOf(o) .. (nameOf(o):find("^BP_UWEOcean") and "*" or "")
            end)
        end
        P("TRACKER " .. nameOf(s) .. " volumes=" .. n .. " [" .. table.concat(names, " ") .. "]")
        for _, k in ipairs({ "CurrentWaterBodyIndex", "CurrentVolume", "PrimaryVolume", "SecondaryVolume", "InnerVolume", "OuterVolume", "WaterBodyBlend" }) do
            local v = try(function() return s[k] end)
            if v ~= "?" then P("TRACKER prop " .. k .. "=" .. str(v)) end
        end
    end
end

local function parse3(s)
    local r, g, b = s:match("^(%-?[%d%.]+),(%-?[%d%.]+),(%-?[%d%.]+)$")
    if not r then return nil end
    return { tonumber(r), tonumber(g), tonumber(b) }
end

local function saveOrig()
    if verbs._wlsOrig then return end
    verbs._wlsOrig = {}
    for _, a in ipairs(regions(true)) do
        pcall(function()
            local w = a.BiomeVolumeComponent.WaterLightSettings
            local e, k = w.BiomeExtinction, w.BiomeExtinctionSkylight
            verbs._wlsOrig[nameOf(a)] = { { e.R, e.G, e.B }, { k.R, k.G, k.B } }
        end)
    end
end

if MODE == "wls_read" then
    saveOrig()
    dump("READ " .. ((ARGS ~= "" and ARGS) or "x"))
    tracker()
    return true, "read"
end

if MODE == "wls_set" then
    saveOrig()
    local ext, sky
    local ALL = ARGS:match("%sall%s*$") ~= nil or ARGS:match("^orig%s+all") ~= nil
    if ARGS:match("^orig") then
        ext, sky = "orig", "orig"
    else
        local a, b = ARGS:match("^(%S+)%s+(%S+)")
        ext, sky = a and parse3(a), b and parse3(b)
        if not ext or not sky then return false, "usage: wls_set r,g,b r,g,b | orig" end
    end
    local n = 0
    for _, a in ipairs(regions(ALL)) do
        local e2, s2 = ext, sky
        if ext == "orig" then
            local o = verbs._wlsOrig[nameOf(a)]
            if o then e2, s2 = o[1], o[2] else e2, s2 = nil, nil end
        end
        if e2 then
            local ok, err = pcall(function()
                local w = a.BiomeVolumeComponent.WaterLightSettings
                w.BiomeExtinction.R = e2[1]; w.BiomeExtinction.G = e2[2]; w.BiomeExtinction.B = e2[3]
                w.BiomeExtinctionSkylight.R = s2[1]; w.BiomeExtinctionSkylight.G = s2[2]; w.BiomeExtinctionSkylight.B = s2[3]
            end)
            P("WRITE " .. nameOf(a) .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err))
            if ok then n = n + 1 end
        end
    end
    dump("IMMEDIATE", ALL)
    after(3, function() dump("AFTER3S", ALL); tracker() end)
    return n > 0, "wls_set regions=" .. n .. " all=" .. tostring(ALL)
end

local function skyFogs()
    local fogs = {}
    for _, f in ipairs(findAll("ExponentialHeightFogComponent")) do
        local own = "?"
        pcall(function() own = nameOf(f:GetOwner()) end)
        if own:find("UWESky") then fogs[#fogs + 1] = f end
    end
    return fogs
end

if MODE == "fogab" then
    -- args: off (volumetric off + density 0) | density0 (density 0, volumetric stays) | voloff (volumetric off, density unchanged) | on / restore
    local fogs = skyFogs()
    verbs._fogSaved = verbs._fogSaved or {}
    local m = ARGS:match("^(%S+)") or "off"
    for i, f in ipairs(fogs) do
        if not verbs._fogSaved[i] then
            verbs._fogSaved[i] = { vol = try(function() return f.bEnableVolumetricFog end), dens = try(function() return f.FogDensity end) }
        end
        local sv = verbs._fogSaved[i]
        local ok, err = pcall(function()
            if m == "off" then
                f:SetVolumetricFog(false); f:SetFogDensity(0.0)
            elseif m == "density0" then
                f:SetVolumetricFog(sv.vol == true); f:SetFogDensity(0.0)
            elseif m == "voloff" then
                f:SetVolumetricFog(false); if type(sv.dens) == "number" then f:SetFogDensity(sv.dens) end
            else
                f:SetVolumetricFog(sv.vol == true); if type(sv.dens) == "number" then f:SetFogDensity(sv.dens) end
            end
        end)
        P(m .. " " .. nameOf(f) .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err) .. " now vol=" .. str(try(function() return f.bEnableVolumetricFog end))
            .. " dens=" .. str(try(function() return f.FogDensity end)) .. " saved vol=" .. str(sv.vol) .. " dens=" .. str(sv.dens))
    end
    P("fogs=" .. #fogs)
    return #fogs > 0, "fogab " .. m .. " fogs=" .. #fogs
end

if MODE == "fogread" then
    local NUM = { "FogDensity", "FogHeightFalloff", "DirectionalInscatteringExponent", "DirectionalInscatteringStartDistance", "VolumetricFogScatteringDistribution",
        "VolumetricFogExtinctionScale", "VolumetricFogDistance", "VolumetricFogStaticLightingScatteringIntensity", "StartDistance", "FogMaxOpacity", "FogCutoffDistance",
        "SkyAtmosphereAmbientContributionColorScale" }
    local COL = { "FogInscatteringLuminance", "FogInscatteringColor", "DirectionalInscatteringLuminance", "DirectionalInscatteringColor", "VolumetricFogAlbedo", "VolumetricFogEmissive" }
    local fogs = skyFogs()
    for _, f in ipairs(fogs) do
        local own = "?"
        pcall(function() own = nameOf(f:GetOwner()) end)
        local parts = { "owner=" .. own, "vol=" .. str(try(function() return f.bEnableVolumetricFog end)), "active=" .. str(try(function() return f:IsActive() end)),
            "visible=" .. str(try(function() return f:IsVisible() end)) }
        for _, k in ipairs(NUM) do
            local v = try(function() return f[k] end)
            parts[#parts + 1] = k .. "=" .. (type(v) == "number" and string.format("%.5f", v) or str(v))
        end
        for _, k in ipairs(COL) do parts[#parts + 1] = k .. "=" .. col(try(function() return f[k] end)) end
        local sf = try(function() return f.SecondFogData end)
        if sf ~= "?" then
            local q = {}
            for _, k in ipairs({ "FogDensity", "FogHeightFalloff", "FogHeightOffset" }) do
                local v = try(function() return sf[k] end)
                q[#q + 1] = k .. "=" .. (type(v) == "number" and string.format("%.5f", v) or str(v))
            end
            parts[#parts + 1] = "SecondFogData{" .. table.concat(q, ",") .. "}"
        else
            parts[#parts + 1] = "SecondFogData=?"
        end
        local loc = "?"
        pcall(function() loc = fmtV(f:GetOwner():K2_GetActorLocation()) end)
        P("FOG " .. ((ARGS ~= "" and ARGS) or "x") .. " " .. nameOf(f) .. " ownerLoc=(" .. loc .. ") " .. table.concat(parts, " "))
    end
    P("fogs=" .. #fogs)
    return #fogs > 0, "fogread fogs=" .. #fogs
end

local function cheatMgr()
    local cm = nil
    pcall(function() local c = FindFirstOf("SN2CheatManager"); if isValid(c) then cm = c end end)
    if not cm then pcall(function() local c = getPC().CheatManager; if isValid(c) then cm = c end end) end
    return cm
end

local function skyActor()
    for _, a in ipairs(findAll("BP_UWESky_C")) do if isValid(a) then return a end end
    return nil
end

local function weatherName(o)
    if o == nil or o == "?" then return "?" end
    local n = "?"
    pcall(function() n = nameOf(o) end)
    return n
end

local function weatherRead(tag)
    local cur0
    local function ret(c) return c end
    local sky = skyActor()
    local cur, nxt, alpha, dens, fall = "?", "?", "?", "?", "?"
    if sky then
        pcall(function() local w = sky.WeatherSyncComponent; cur = weatherName(w.CurrentWeather); nxt = weatherName(w.NextWeather); alpha = str(w.TransitionAlpha) end)
        pcall(function() local f = skyFogs()[1]; dens = str(f.FogDensity); fall = str(f.FogHeightFalloff) end)
    end
    P(tag .. " current=" .. cur .. " next=" .. nxt .. " alpha=" .. alpha .. " fogDensity=" .. dens .. " falloff=" .. fall)
    return cur
end

local function findWeatherAsset(nm)
    local o = nil
    for _, x in ipairs(findAll("BP_DA_WeatherBase_C")) do if nameOf(x) == nm then o = x; break end end
    if not o then pcall(function() local c = StaticFindObject("/UWEWeather/WeatherTypes/" .. nm .. "." .. nm); if isValid(c) then o = c end end) end
    return o
end

-- pin methods (2026-11-29): m1 = EnableWeather(false) + Set*Weather; m2 = Current/NextWeatherOverride; m3 = CurrentWeather/NextWeather direct; each then sky:UpdateWeather()
local PIN = {
    m1 = function(nm)
        local cm = cheatMgr()
        if not cm then return "no cheat manager" end
        local r = {}
        for _, st in ipairs({ { "EnableWeather", false }, { "SetCurrentWeather", nm }, { "SetNextWeather", nm } }) do
            local ok, e = pcall(function() cm[st[1]](cm, st[2]) end)
            r[#r + 1] = st[1] .. "=" .. tostring(ok) .. (ok and "" or (":" .. tostring(e)))
        end
        return table.concat(r, " ")
    end,
    m2 = function(nm)
        local sky, a = skyActor(), findWeatherAsset(nm)
        if not sky or not a then return "sky=" .. tostring(sky ~= nil) .. " asset=" .. tostring(a ~= nil) end
        local w, r = sky.WeatherSyncComponent, {}
        for _, k in ipairs({ "CurrentWeatherOverride", "NextWeatherOverride" }) do
            local ok, e = pcall(function() w[k] = a end)
            r[#r + 1] = k .. "=" .. tostring(ok) .. (ok and "" or (":" .. tostring(e)))
        end
        local ok, e = pcall(function() w.TransitionAlphaOverride = 0.0 end)
        r[#r + 1] = "TransitionAlphaOverride=" .. tostring(ok)
        return table.concat(r, " ")
    end,
    m3 = function(nm)
        local sky, a = skyActor(), findWeatherAsset(nm)
        if not sky or not a then return "sky=" .. tostring(sky ~= nil) .. " asset=" .. tostring(a ~= nil) end
        local w, r = sky.WeatherSyncComponent, {}
        for _, k in ipairs({ "CurrentWeather", "NextWeather" }) do
            local ok, e = pcall(function() w[k] = a end)
            r[#r + 1] = k .. "=" .. tostring(ok) .. (ok and "" or (":" .. tostring(e)))
        end
        local ok = pcall(function() w.TransitionAlpha = 0.0 end)
        r[#r + 1] = "TransitionAlpha=" .. tostring(ok)
        return table.concat(r, " ")
    end,
}

if MODE == "weather" then
    -- weather <Name>|read : pin current + next weather via SN2CheatManager (EnableWeather(false) is NOT called: it may stop UpdateWeather); then call sky:UpdateWeather() and read back
    local nm = ARGS:match("^(%S+)") or "read"
    weatherRead("BEFORE")
    local meth = ARGS:match("^%S+%s+(m%d)")
    local auto = ARGS:match("^%S+%s+auto")
    if nm ~= "read" and (meth or auto) then
        if not nm:find("^DA_") then nm = "DA_" .. nm end
        local order = meth and { meth } or { "m1", "m2", "m3" }
        local function try1(i)
            local m = order[i]
            if not m then P("PIN FAILED all methods"); return end
            P("PIN try " .. m .. " " .. tostring(PIN[m](nm)))
            local sky = skyActor()
            if sky then local ok, e = pcall(function() sky:UpdateWeather() end); P("UpdateWeather() ok=" .. tostring(ok)) end
            after(2, function()
                local cur = weatherRead("CHECK " .. m)
                if cur == nm then P("PIN OK method=" .. m) else try1(i + 1) end
            end)
        end
        try1(1)
        return true, "weather pin " .. nm
    end
    if nm ~= "read" then
        if not nm:find("^DA_") then nm = "DA_" .. nm end
        local cm = cheatMgr()
        if not cm then return false, "no cheat manager" end
        local ok1, e1 = pcall(function() cm:SetCurrentWeather(nm) end)
        local ok2, e2 = pcall(function() cm:SetNextWeather(nm) end)
        P("SET " .. nm .. " cur ok=" .. tostring(ok1) .. " " .. tostring(ok1 and "" or e1) .. " next ok=" .. tostring(ok2) .. " " .. tostring(ok2 and "" or e2))
        weatherRead("IMMEDIATE")
        local sky = skyActor()
        if sky then
            local ok3, e3 = pcall(function() sky:UpdateWeather() end)
            P("UpdateWeather() ok=" .. tostring(ok3) .. " " .. tostring(ok3 and "" or e3))
        end
        after(3, function() weatherRead("AFTER3S") end)
    end
    return true, "weather " .. nm
end

local function setCol(c, rgba, isColor)
    c.R = rgba[1]; c.G = rgba[2]; c.B = rgba[3]
    if rgba[4] then c.A = rgba[4] end
end

if MODE == "fogset" then
    -- fogset key=value ...  (value xN = multiply the current value)  keys: FogDensity, VolumetricFogExtinctionScale, FogHeightFalloff (numbers), VolumetricFogAlbedo=r,g,b (0-255), restore
    local fogs = skyFogs()
    verbs._fogSet0 = verbs._fogSet0 or {}
    for i, f in ipairs(fogs) do
        if not verbs._fogSet0[i] then
            local a = nil
            pcall(function() local c = f.VolumetricFogAlbedo; a = { c.R, c.G, c.B, c.A } end)
            verbs._fogSet0[i] = { dens = try(function() return f.FogDensity end), ext = try(function() return f.VolumetricFogExtinctionScale end),
                fall = try(function() return f.FogHeightFalloff end), alb = a }
        end
        local sv = verbs._fogSet0[i]
        local pairsList = {}
        if ARGS:match("^restore") then
            pairsList = { { "VolumetricFogExtinctionScale", sv.ext }, { "VolumetricFogAlbedo", sv.alb } }  -- density/falloff belong to the weather: re-run "weather <Name>" to reset them
        else
            for k, v in ARGS:gmatch("(%w+)=(%S+)") do
                local r, g, b = v:match("^(%d+),(%d+),(%d+)$")
                local mul = v:match("^x([%d%.]+)$")
                if mul then
                    local cur = try(function() return f[k] end)
                    pairsList[#pairsList + 1] = { k, type(cur) == "number" and cur * tonumber(mul) or nil }
                elseif r then pairsList[#pairsList + 1] = { k, { tonumber(r), tonumber(g), tonumber(b), 255 } }
                else pairsList[#pairsList + 1] = { k, tonumber(v) } end
            end
        end
        for _, kv in ipairs(pairsList) do
            local k, v = kv[1], kv[2]
            local ok, err = pcall(function()
                if k == "FogDensity" and type(v) == "number" then f:SetFogDensity(v)
                elseif k == "VolumetricFogExtinctionScale" and type(v) == "number" then f:SetVolumetricFogExtinctionScale(v)
                elseif k == "FogHeightFalloff" and type(v) == "number" then f:SetFogHeightFalloff(v)
                elseif k == "VolumetricFogAlbedo" and type(v) == "table" then local c = f.VolumetricFogAlbedo; setCol(c, v); f.VolumetricFogAlbedo = c
                else error("unsupported " .. k) end
            end)
            if not ok then
                -- fallback: direct property write
                ok, err = pcall(function()
                    if type(v) == "table" then setCol(f[k], v) else f[k] = v end
                end)
                P("fallback-write " .. k .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err))
            else
                P("set " .. k .. " ok=true")
            end
        end
        pcall(function() f:MarkRenderStateDirty() end)
        local al = try(function() return f.VolumetricFogAlbedo end)
        P("READBACK dens=" .. str(try(function() return f.FogDensity end)) .. " ext=" .. str(try(function() return f.VolumetricFogExtinctionScale end))
            .. " fall=" .. str(try(function() return f.FogHeightFalloff end)) .. " albedo=" .. (al ~= "?" and string.format("(%s,%s,%s)", str(al.R), str(al.G), str(al.B)) or "?")
            .. " vol=" .. str(try(function() return f.bEnableVolumetricFog end)))
    end
    return #fogs > 0, "fogset fogs=" .. #fogs
end

-- leak <v>|read|restore : LumenSkylightLeaking on the pawn BasePostProcess (the component `ppx` drives). Lines: WLS leak ...
if MODE == "leak" then
    local c = nil
    for _, x in ipairs(findAll("PostProcessComponent")) do
        if nameOf(x) == "BasePostProcess" then c = x; break end
    end
    if not c then P("no BasePostProcess"); return false, "no BasePostProcess" end
    local a = ARGS:match("^%s*(%S+)") or "read"
    local function rb(tag)
        local s = c.Settings
        P(tag .. " BasePostProcess bOverride=" .. str(try(function() return s.bOverride_LumenSkylightLeaking end))
            .. " LumenSkylightLeaking=" .. str(try(function() return s.LumenSkylightLeaking end))
            .. " enabled=" .. str(try(function() return c.bEnabled end)) .. " prio=" .. str(try(function() return c.Priority end)))
    end
    if a == "read" then
        rb("READ")
        for _, v in ipairs(findAll("PostProcessVolume")) do
            local s = try(function() return v.Settings end)
            P("PPV " .. nameOf(v) .. " unbound=" .. str(try(function() return v.bUnbound end)) .. " prio=" .. str(try(function() return v.Priority end))
                .. " bOverride=" .. str(try(function() return s.bOverride_LumenSkylightLeaking end)) .. " leak=" .. str(try(function() return s.LumenSkylightLeaking end)))
        end
        local ksl = try(function() return StaticFindObject("/Script/Engine.Default__KismetSystemLibrary") end)
        for _, cv in ipairs({ "r.UWESkylightLeakingPrototypeAbsorption", "r.Lumen.Reflections.Allow", "r.SkylightLeaking" }) do
            P("CVAR " .. cv .. " float=" .. str(try(function() return ksl:GetConsoleVariableFloatValue(cv) end))
                .. " int=" .. str(try(function() return ksl:GetConsoleVariableIntValue(cv) end)))
        end
        return true, "leak read"
    end
    if a == "restore" then
        c.Settings.bOverride_LumenSkylightLeaking = false
        rb("RESTORE")
        return true, "leak restore"
    end
    local v = tonumber(a)
    if not v then return false, "bad leak value" end
    c.bEnabled = true
    local s = c.Settings
    s.bOverride_LumenSkylightLeaking = true
    s.LumenSkylightLeaking = v
    rb("SET " .. tostring(v))
    return true, "leak " .. tostring(v)
end

-- ppread [label]: read-only. Pawn BasePostProcess and every PostProcessVolume: enabled/unbound/prio/blend weight and the exposure + leak + indirect override flags and values.
if MODE == "ppread" then
    local flds = { "AutoExposureMethod", "AutoExposureMinBrightness", "AutoExposureMaxBrightness", "AutoExposureBias", "LumenSkylightLeaking", "IndirectLightingIntensity" }
    local function dump(tag, o)
        local s = try(function() return o.Settings end)
        local parts = {}
        for _, f in ipairs(flds) do
            parts[#parts + 1] = f .. "=" .. str(try(function() return s[f] end)) .. "(ov=" .. str(try(function() return s["bOverride_" .. f] end)) .. ")"
        end
        P(tag .. " " .. nameOf(o) .. " enabled=" .. str(try(function() return o.bEnabled end)) .. " unbound=" .. str(try(function() return o.bUnbound end))
            .. " prio=" .. str(try(function() return o.Priority end)) .. " blendW=" .. str(try(function() return o.BlendWeight end)) .. " " .. table.concat(parts, " "))
    end
    for _, x in ipairs(findAll("PostProcessComponent")) do dump("PPC", x) end
    for _, v in ipairs(findAll("PostProcessVolume")) do dump("PPV", v) end
    return true, "ppread"
end

-- ppv bias=<x> min=<x> max=<x> leak=<x> (any subset): runtime write on the map's unbound PostProcessVolume (SN2_ExposurePPV, PostProcessVolume_0). Investigation 2026-11-29 (cooked bake 4x dark).
if MODE == "ppv" then
    local kv = {}
    for k, v in ARGS:gmatch("(%a+)=([%-%d%.]+)") do kv[k] = tonumber(v) end
    local n = 0
    for _, v in ipairs(findAll("PostProcessVolume")) do
        local ok, err = pcall(function()
            local s = v.Settings
            if kv.bias then s.bOverride_AutoExposureBias = true; s.AutoExposureBias = kv.bias end
            if kv.min then s.bOverride_AutoExposureMinBrightness = true; s.AutoExposureMinBrightness = kv.min end
            if kv.max then s.bOverride_AutoExposureMaxBrightness = true; s.AutoExposureMaxBrightness = kv.max end
            if kv.leak then s.bOverride_LumenSkylightLeaking = true; s.LumenSkylightLeaking = kv.leak end
        end)
        local s2 = try(function() return v.Settings end)
        P("SET " .. nameOf(v) .. " ok=" .. tostring(ok) .. " " .. tostring(ok and "" or err) .. " bias=" .. str(try(function() return s2.AutoExposureBias end))
            .. " min=" .. str(try(function() return s2.AutoExposureMinBrightness end)) .. " max=" .. str(try(function() return s2.AutoExposureMaxBrightness end))
            .. " leak=" .. str(try(function() return s2.LumenSkylightLeaking end)))
        if ok then n = n + 1 end
    end
    return n > 0, "ppv set " .. ARGS
end

return false, "unknown mode " .. tostring(MODE)
