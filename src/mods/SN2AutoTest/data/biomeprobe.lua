-- TEMPORARY diagnostic (2026-11-29, biome ambience investigation, research/features/biome_ambience.md). In-memory only, read + write of test values.
-- Verbs (registered in main.lua; MODE = verb name; lines "BPROBE <verb> ..."):
--   bp_read [label]                          for the region(s) that contain the pawn (box test), the 2 nearest regions and the ocean region: transform, box extent,
--                                            mesh component scale/bounds, post-process component fields, tracker slot (CurrentWaterBodyIndex/BlendType from the MID).
--   bp_set <r,g,b> <r,g,b> <boxes|ocean|both> write BiomeExtinction (1st) and BiomeExtinctionSkylight (2nd) on the component struct of those regions; "orig both" restores.
--   bp_pp <weight> <sat>                     on the box that contains the pawn: PostProcessComponent BlendWeight=<weight>, Settings ColorSaturation=<sat> (override on); "orig" restores.
local P = function(s) log("BPROBE " .. MODE .. " " .. s) end

local function num(v, f) if type(v) == "number" then return string.format(f or "%.2f", v) end return str(v) end
local function vec(v)
    if v == nil or v == "?" then return "?" end
    local x, y, z = nil, nil, nil
    pcall(function() x, y, z = v.X, v.Y, v.Z end)
    if type(x) ~= "number" then return "?" end
    return string.format("%.2f,%.2f,%.2f", x, y, z)
end
local function col(c)
    if c == nil then return "?" end
    local r, g, b = nil, nil, nil
    pcall(function() r, g, b = c.R, c.G, c.B end)
    if type(r) ~= "number" then return "?" end
    return string.format("(%.4f,%.4f,%.4f)", r, g, b)
end

local function regions()
    local out, seen = {}, {}
    for _, cn in ipairs({ "BP_UWEOceanBiomeRegionActor_C", "BP_UWEWaterBiomeRegionActor_C" }) do
        for _, a in ipairs(findAll(cn)) do
            local n = nameOf(a)
            if not seen[n] and not n:find("^Default__") then seen[n] = true; out[#out + 1] = a end
        end
    end
    return out
end
local function isOcean(a) return nameOf(a):find("^BP_UWEOcean") ~= nil end

local function pawnPos()
    local p = nil
    pcall(function() p = getPawn(getPC()):K2_GetActorLocation() end)
    return p
end

-- pawn inside the region's box? uses WaterBoxVolumeComponent.BoxExtent x component world scale, yaw only. Returns inside, localX, localY, localZ (in units of half extent)
local function inside(a, p)
    if not p then return false end
    local ok, res = pcall(function()
        local c = a.WaterBoxVolumeComponent
        local ext = c.BoxExtent
        local sc = c:K2_GetComponentScale()
        local loc = c:K2_GetComponentLocation()
        local rot = c:K2_GetComponentRotation()
        local dx, dy, dz = p.X - loc.X, p.Y - loc.Y, p.Z - loc.Z
        local yaw = math.rad(rot.Yaw or 0)
        local lx = dx * math.cos(yaw) + dy * math.sin(yaw)
        local ly = -dx * math.sin(yaw) + dy * math.cos(yaw)
        local hx, hy, hz = ext.X * sc.X, ext.Y * sc.Y, ext.Z * sc.Z
        return { math.abs(lx) <= hx and math.abs(ly) <= hy and math.abs(dz) <= hz, hx, hy, hz }
    end)
    if ok and res then return res[1], res[2], res[3], res[4] end
    return false
end

local function rd0(m, key)
    local arr = nil
    pcall(function() arr = m.ScalarParameterValues end)
    local n = 0
    if arr then pcall(function() n = arr:GetArrayNum() end) end
    for i = 1, n do
        local nm, v = nil, nil
        pcall(function() nm = str(arr[i].ParameterInfo.Name); v = arr[i].ParameterValue end)
        if nm == key then return v end
    end
    return nil
end

local function describe(tag, a, p)
    local ins, hx, hy, hz = inside(a, p)
    local rc = a.RootComponent
    local box = try(function() return a.WaterBoxVolumeComponent end)
    local mesh = try(function() return a.WaterStaticMeshComponent end)
    local pp = try(function() return a.PostProcessComponent end)
    local bvc = try(function() return a.BiomeVolumeComponent end)
    local mid = nil
    pcall(function() mid = mesh:GetMaterial(0) end)
    local idx, bl = "?", "?"
    if isValid(mid) then idx = tostring(rd0(mid, "CurrentWaterBodyIndex")); bl = tostring(rd0(mid, "CurrentWaterBodyBlendType")) end
    P(string.format("%s REGION %s inside=%s half=(%s,%s,%s) actorLoc=(%s) actorScale=(%s) actorRotYaw=%s volType=%s tslot=%s tblend=%s",
        tag, nameOf(a), tostring(ins), num(hx, "%.0f"), num(hy, "%.0f"), num(hz, "%.0f"), vec(try(function() return a:K2_GetActorLocation() end)),
        vec(try(function() return a:GetActorScale3D() end)), num(try(function() return a:K2_GetActorRotation().Yaw end), "%.2f"),
        str(try(function() return a.BiomeRegionVolumeType end)), idx, bl))
    P(string.format("%s   BOX comp BoxExtent=(%s) worldScale=(%s) worldLoc=(%s) collision=%s overlap=%s", tag, vec(try(function() return box.BoxExtent end)),
        vec(try(function() return box:K2_GetComponentScale() end)), vec(try(function() return box:K2_GetComponentLocation() end)),
        str(try(function() return box:GetCollisionProfileName():ToString() end)), str(try(function() return box:GetGenerateOverlapEvents() end))))
    local bnd = try(function() return mesh.Bounds end)
    P(string.format("%s   MESH mesh=%s relScale=(%s) worldScale=(%s) boundsOrigin=(%s) boundsExtent=(%s) visible=%s hiddenInGame=%s tsp=%s", tag,
        str(try(function() return mesh.StaticMesh:GetFName():ToString() end)), vec(try(function() return mesh.RelativeScale3D end)),
        vec(try(function() return mesh:K2_GetComponentScale() end)), vec(try(function() return bnd.Origin end)), vec(try(function() return bnd.BoxExtent end)),
        str(try(function() return mesh:IsVisible() end)), str(try(function() return mesh.bHiddenInGame end)), str(try(function() return mesh.TranslucencySortPriority end))))
    P(string.format("%s   PP prio=%s radius=%s weight=%s unbound=%s enabled=%s attachParent=%s", tag, str(try(function() return pp.Priority end)),
        str(try(function() return pp.BlendRadius end)), str(try(function() return pp.BlendWeight end)), str(try(function() return pp.bUnbound end)),
        str(try(function() return pp.bEnabled end)), str(try(function() return pp:GetAttachParent():GetFName():ToString() end))))
    local w = try(function() return bvc.WaterLightSettings end)
    P(string.format("%s   WLS ext=%s sky=%s scaleDir=%s scaleSky=%s albedo=%s fogDist=%s fogThick=%s fogBase=%s fogW=%s blendType=%s blendDist=%s", tag,
        col(try(function() return w.BiomeExtinction end)), col(try(function() return w.BiomeExtinctionSkylight end)),
        num(try(function() return w.BiomeExtinctionScaleDirectionalLight end)), num(try(function() return w.BiomeExtinctionScaleSkylight end)),
        col(try(function() return w.BiomeAlbedo end)), num(try(function() return w.WaterFogDistance end), "%.0f"), num(try(function() return w.WaterFogThickness end)),
        num(try(function() return w.WaterFogBaseThickness end)), num(try(function() return w.WaterFogOpacityWeight end)),
        str(try(function() return w.BiomeBlendType end)), num(try(function() return w.BiomeBlendDistance end), "%.0f")))
end

local function saveOrig()
    if verbs._bpOrig then return end
    verbs._bpOrig = {}
    for _, a in ipairs(regions()) do
        pcall(function()
            local w = a.BiomeVolumeComponent.WaterLightSettings
            local e, k = w.BiomeExtinction, w.BiomeExtinctionSkylight
            verbs._bpOrig[nameOf(a)] = { { e.R, e.G, e.B }, { k.R, k.G, k.B } }
        end)
    end
end

local function parse3(s)
    local r, g, b = s:match("^(%-?[%d%.]+),(%-?[%d%.]+),(%-?[%d%.]+)$")
    if not r then return nil end
    return { tonumber(r), tonumber(g), tonumber(b) }
end

if MODE == "bp_read" then
    saveOrig()
    local p = pawnPos()
    P("READ " .. ((ARGS ~= "" and ARGS) or "x") .. " pawn=(" .. vec(p) .. ")")
    local rs = regions()
    local rows = {}
    for _, a in ipairs(rs) do
        local loc = try(function() return a:K2_GetActorLocation() end)
        local d = 1e18
        pcall(function() d = math.sqrt((loc.X - p.X) ^ 2 + (loc.Y - p.Y) ^ 2 + (loc.Z - p.Z) ^ 2) end)
        rows[#rows + 1] = { a = a, d = d, ins = (not isOcean(a)) and inside(a, p) or false }
    end
    table.sort(rows, function(x, y) return x.d < y.d end)
    local nIns, nNear = 0, 0
    for _, r in ipairs(rows) do
        if isOcean(r.a) then
            describe("OCEAN", r.a, p)
        elseif r.ins then
            nIns = nIns + 1
            describe("INSIDE", r.a, p)
        end
    end
    for _, r in ipairs(rows) do
        if not isOcean(r.a) and not r.ins and nNear < 2 then
            nNear = nNear + 1
            describe("NEAR", r.a, p)
        end
    end
    P("READ summary regions=" .. #rs .. " boxesContainingPawn=" .. nIns)
    for _, s in ipairs(findAll("UWEBiomeTrackerSubsystem")) do
        local n = 0
        pcall(function() n = s.Volumes:GetArrayNum() end)
        P("TRACKER volumes=" .. n)
    end
    return true, "read inside=" .. nIns
end

if MODE == "bp_set" then
    saveOrig()
    local a1, a2, a3 = ARGS:match("^(%S+)%s+(%S+)%s*(%S*)")
    if not a1 then return false, "usage: bp_set r,g,b r,g,b boxes|ocean|both | orig both" end
    local ext, sky, which
    if a1 == "orig" then ext, sky, which = "orig", "orig", (a2 ~= "" and a2) or "both" else ext, sky, which = parse3(a1), parse3(a2), (a3 ~= "" and a3) or "both" end
    if not ext or not sky then return false, "bad colour" end
    local n = 0
    for _, a in ipairs(regions()) do
        local oc = isOcean(a)
        if (which == "both") or (which == "ocean" and oc) or (which == "boxes" and not oc) then
            local e2, s2 = ext, sky
            if ext == "orig" then
                local o = verbs._bpOrig[nameOf(a)]
                if o then e2, s2 = o[1], o[2] else e2, s2 = nil, nil end
            end
            if e2 then
                local ok = pcall(function()
                    local w = a.BiomeVolumeComponent.WaterLightSettings
                    w.BiomeExtinction.R = e2[1]; w.BiomeExtinction.G = e2[2]; w.BiomeExtinction.B = e2[3]
                    w.BiomeExtinctionSkylight.R = s2[1]; w.BiomeExtinctionSkylight.G = s2[2]; w.BiomeExtinctionSkylight.B = s2[3]
                end)
                if ok then n = n + 1 end
            end
        end
    end
    P("WRITE which=" .. which .. " regions=" .. n)
    -- read-back of one box and the ocean
    local shown = 0
    for _, a in ipairs(regions()) do
        if isOcean(a) or shown < 1 then
            if not isOcean(a) then shown = shown + 1 end
            local w = try(function() return a.BiomeVolumeComponent.WaterLightSettings end)
            P("READBACK " .. nameOf(a) .. " ext=" .. col(try(function() return w.BiomeExtinction end)) .. " sky=" .. col(try(function() return w.BiomeExtinctionSkylight end)))
        end
    end
    return n > 0, "bp_set " .. which .. " regions=" .. n
end

-- bp_wl key=value ... [ocean]   generic WaterLightSettings write on every box region (and the ocean region when the word "ocean" is given); "orig" restores.
--   scalar keys: ScaleD (BiomeExtinctionScaleDirectionalLight), ScaleS (BiomeExtinctionScaleSkylight), FogDist (WaterFogDistance), FogThick (WaterFogThickness), FogBase (WaterFogBaseThickness)
--   colour keys (r,g,b): ext (BiomeExtinction), sky (BiomeExtinctionSkylight), albedo (BiomeAlbedo), emis (Advanced.BiomeEmissive)
if MODE == "bp_wl" then
    verbs._bpWL = verbs._bpWL or {}
    local SC = { ScaleD = "BiomeExtinctionScaleDirectionalLight", ScaleS = "BiomeExtinctionScaleSkylight", FogDist = "WaterFogDistance", FogThick = "WaterFogThickness", FogBase = "WaterFogBaseThickness" }
    local CO = { ext = "BiomeExtinction", sky = "BiomeExtinctionSkylight", albedo = "BiomeAlbedo" }
    local restore = ARGS:match("^%s*orig") ~= nil
    local withOcean = ARGS:find("ocean") ~= nil
    local n = 0
    for _, a in ipairs(regions()) do
        local oc = isOcean(a)
        if (not oc) or withOcean or restore then
            local nm = nameOf(a)
            local w = try(function() return a.BiomeVolumeComponent.WaterLightSettings end)
            if w and type(w) ~= "string" then
                if not verbs._bpWL[nm] then
                    local o = {}
                    for k, f in pairs(SC) do o[k] = try(function() return w[f] end) end
                    for k, f in pairs(CO) do
                        local c = try(function() return w[f] end)
                        if c and type(c) ~= "string" then o[k] = { c.R, c.G, c.B } end
                    end
                    verbs._bpWL[nm] = o
                end
                local o = verbs._bpWL[nm]
                local function setSc(k, v) pcall(function() w[SC[k]] = v end) end
                local function setCo(k, t) pcall(function() local c = w[CO[k]]; c.R = t[1]; c.G = t[2]; c.B = t[3] end) end
                if restore then
                    for k in pairs(SC) do if type(o[k]) == "number" then setSc(k, o[k]) end end
                    for k in pairs(CO) do if type(o[k]) == "table" then setCo(k, o[k]) end end
                    n = n + 1
                else
                    for k, v in ARGS:gmatch("(%w+)=(%S+)") do
                        if SC[k] and tonumber(v) then setSc(k, tonumber(v)) end
                        if CO[k] then local t = parse3(v); if t then setCo(k, t) end end
                    end
                    n = n + 1
                end
            end
        end
    end
    -- read-back of the first box
    for _, a in ipairs(regions()) do
        if not isOcean(a) then
            local w = try(function() return a.BiomeVolumeComponent.WaterLightSettings end)
            P("READBACK " .. nameOf(a) .. " ext=" .. col(try(function() return w.BiomeExtinction end)) .. " sky=" .. col(try(function() return w.BiomeExtinctionSkylight end))
                .. " albedo=" .. col(try(function() return w.BiomeAlbedo end)) .. " scaleD=" .. str(try(function() return w.BiomeExtinctionScaleDirectionalLight end))
                .. " scaleS=" .. str(try(function() return w.BiomeExtinctionScaleSkylight end)) .. " fogDist=" .. str(try(function() return w.WaterFogDistance end)))
            break
        end
    end
    P("WL args=" .. ARGS .. " regions=" .. n)
    return n > 0, "bp_wl regions=" .. n
end

-- bp_mic key=value ...   writes the dynamic material instance (mesh slot 0) of every BOX region that contains the pawn. (the MIC fog in-scatter inputs)
--   ext=r,g,b -> BiomeExtinctionColorDirectionalLight + BiomeExtinctionColorSkylight; albedo=r,g,b -> BiomeAlbedo; fogd=<number> -> WaterFogDistance (+Rcp)
--   "bp_mic orig" restores the values saved at first write.
if MODE == "bp_mic" then
    verbs._bpMic = verbs._bpMic or {}
    local restore = ARGS:match("^%s*orig") ~= nil
    local p = pawnPos()
    local n = 0
    local VEC = { "BiomeExtinctionColorDirectionalLight", "BiomeExtinctionColorSkylight", "BiomeAlbedo" }
    for _, a in ipairs(regions()) do
        if not isOcean(a) and (restore or inside(a, p)) then
            local mesh = try(function() return a.WaterStaticMeshComponent end)
            local mid = nil
            pcall(function() mid = mesh:GetMaterial(0) end)
            if isValid(mid) then
                local nm = nameOf(a)
                if not verbs._bpMic[nm] then
                    local o = {}
                    for _, k in ipairs(VEC) do
                        local c = nil
                        pcall(function()
                            local arr = mid.VectorParameterValues
                            for i = 1, arr:GetArrayNum() do
                                if str(arr[i].ParameterInfo.Name) == k then c = arr[i].ParameterValue end
                            end
                        end)
                        if c then o[k] = { c.R, c.G, c.B, c.A } end
                    end
                    o.fogd = rd0(mid, "WaterFogDistance")
                    verbs._bpMic[nm] = o
                end
                local o = verbs._bpMic[nm]
                local function setV(k, t)
                    local ok, e = pcall(function() mid:SetVectorParameterValue(FName(k), { R = t[1], G = t[2], B = t[3], A = t[4] or 1.0 }) end)
                    if not ok then P("SETV FAIL " .. k .. " " .. tostring(e)) end
                end
                local function setFog(v)
                    pcall(function() mid:SetScalarParameterValue(FName("WaterFogDistance"), v) end)
                    pcall(function() mid:SetScalarParameterValue(FName("WaterFogDistanceRcp"), 1.0 / v) end)
                end
                if restore then
                    for _, k in ipairs(VEC) do if o[k] then setV(k, o[k]) end end
                    if o.fogd then setFog(o.fogd) end
                else
                    for k, v in ARGS:gmatch("(%w+)=(%S+)") do
                        if k == "ext" then local t = parse3(v); if t then setV(VEC[1], t); setV(VEC[2], t) end end
                        if k == "albedo" then local t = parse3(v); if t then setV(VEC[3], t) end end
                        if k == "fogd" and tonumber(v) then setFog(tonumber(v)) end
                    end
                end
                n = n + 1
                P("MIC " .. nm .. " args=" .. ARGS .. " saved=" .. tostring(o["BiomeAlbedo"] and table.concat(o["BiomeAlbedo"], ",")))
            end
        end
    end
    return n > 0, "bp_mic regions=" .. n
end

-- bp_fix boxonly|full: in-memory size-convention test on every box region. The planned half extent h = BoxExtent as written by the placer (runtime component scale 0.5 halves it).
--   boxonly: actor scale 2 -> box half = h (correct), mesh stays 100*2 cm (tiny)
--   full   : actor scale h/50, BoxExtent (100,100,100), mesh relScale 100 -> box half = 50*scale = h, mesh full size = 100*scale = 2h (stock convention)
if MODE == "bp_fix" then
    verbs._bpHalf = verbs._bpHalf or {}
    local mode = ARGS:match("^(%S+)") or "full"
    local n = 0
    for _, a in ipairs(regions()) do
        if not isOcean(a) then
            local nm = nameOf(a)
            if not verbs._bpHalf[nm] then
                local e = try(function() return a.WaterBoxVolumeComponent.BoxExtent end)
                if type(e) ~= "string" then verbs._bpHalf[nm] = { e.X, e.Y, e.Z } end
            end
            local h = verbs._bpHalf[nm]
            if h then
                local ok, err = pcall(function()
                    if mode == "boxonly" then
                        a:SetActorScale3D({ X = 2, Y = 2, Z = 2 })
                    else
                        a.WaterBoxVolumeComponent.BoxExtent = { X = 100, Y = 100, Z = 100 }
                        a:SetActorScale3D({ X = h[1] / 50, Y = h[2] / 50, Z = h[3] / 50 })
                    end
                end)
                if ok then n = n + 1 elseif n == 0 then P("fix error " .. tostring(err)) end
            end
        end
    end
    P("FIX " .. mode .. " regions=" .. n)
    return n > 0, "bp_fix " .. mode .. " " .. n
end

if MODE == "bp_pp" then
    local p = pawnPos()
    local target = nil
    for _, a in ipairs(regions()) do
        if not isOcean(a) and inside(a, p) then target = a; break end
    end
    if not target then P("no box contains the pawn"); return false, "no box" end
    local c = target.PostProcessComponent
    verbs._bpPP = verbs._bpPP or {}
    if not verbs._bpPP[nameOf(target)] then
        verbs._bpPP[nameOf(target)] = { w = try(function() return c.BlendWeight end), prio = try(function() return c.Priority end) }
    end
    local function rb(tag)
        local s = c.Settings
        P(tag .. " " .. nameOf(target) .. " weight=" .. str(try(function() return c.BlendWeight end)) .. " prio=" .. str(try(function() return c.Priority end))
            .. " enabled=" .. str(try(function() return c.bEnabled end)) .. " unbound=" .. str(try(function() return c.bUnbound end))
            .. " ovSat=" .. str(try(function() return s.bOverride_ColorSaturation end)) .. " sat=" .. vec(try(function() return s.ColorSaturation end))
            .. " satW=" .. str(try(function() return s.ColorSaturation.W end))
            .. " bias=" .. str(try(function() return s.AutoExposureBias end)) .. " ovBias=" .. str(try(function() return s.bOverride_AutoExposureBias end))
            .. " expMin=" .. str(try(function() return s.AutoExposureMinBrightness end)) .. " expMax=" .. str(try(function() return s.AutoExposureMaxBrightness end))
            .. " skyLeak=" .. str(try(function() return s.LumenSkylightLeaking end)))
    end
    if ARGS:match("^orig") then
        pcall(function() c.Settings.bOverride_ColorSaturation = false end)
        local o = verbs._bpPP[nameOf(target)]
        if o and type(o.w) == "number" then pcall(function() c.BlendWeight = o.w end) end
        rb("RESTORE")
        return true, "bp_pp restore"
    end
    local w, sat, bias = ARGS:match("^(%S+)%s+(%S+)%s*(%S*)")
    local noSat = (sat == "-")
    w, sat, bias = tonumber(w), tonumber(sat), tonumber(bias)
    if noSat then sat = 1.0 end
    if not w or not sat then return false, "usage: bp_pp <weight> <sat|-> [bias] | orig" end
    pcall(function() c.bEnabled = true; c.BlendWeight = w end)
    pcall(function()
        local s = c.Settings
        if not noSat then
            s.bOverride_ColorSaturation = true
            s.ColorSaturation.X = sat; s.ColorSaturation.Y = sat; s.ColorSaturation.Z = sat; s.ColorSaturation.W = 1.0
        end
        if bias then s.bOverride_AutoExposureBias = true; s.AutoExposureBias = bias end
    end)
    rb("SET")
    after(3, function() rb("AFTER3S") end)
    return true, "bp_pp " .. tostring(w) .. " " .. tostring(sat)
end

return false, "unknown verb " .. tostring(MODE)
