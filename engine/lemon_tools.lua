local commands = {
    { "zzdate", "日期" },
    { "zztime", "时间" },
    { "zzweek", "星期" },
    { "zziso", "ISO 8601 日期时间" },
    { "zzuni", "Unicode 字符 例如 zzuni4e2d" },
    { "zzunit", "单位换算 例如 zzunit2.5km" },
}

local units = {
    km = { {1000, "m"}, {0.621371192, "mi"} },
    mi = { {1.609344, "km"}, {5280, "ft"} },
    m  = { {100, "cm"}, {3.280839895, "ft"} },
    cm = { {0.01, "m"}, {0.393700787, "in"} },
    ft = { {0.3048, "m"}, {12, "in"} },
    ["in"] = { {2.54, "cm"}, {1 / 12, "ft"} },
    kg = { {1000, "g"}, {2.204622622, "lb"} },
    g  = { {0.001, "kg"}, {0.035273962, "oz"} },
    lb = { {0.45359237, "kg"}, {16, "oz"} },
    oz = { {28.349523125, "g"}, {1 / 16, "lb"} },
}

local function iso_datetime()
    local value = os.date("%Y-%m-%dT%H:%M:%S%z")
    return (value:gsub("([+-]%d%d)(%d%d)$", "%1:%2"))
end

local function translate(input, segment)
    if not segment:has_tag("lemon_tools") then return end

    local function emit(text, comment)
        local candidate = Candidate("lemon_tools", segment.start, segment._end, text, comment)
        candidate.quality = 1000
        yield(candidate)
    end

    if input == "zz" then
        for _, command in ipairs(commands) do
            emit(command[1], command[2])
        end
    elseif input == "zzdate" then
        emit(os.date("%Y-%m-%d"), "日期")
        emit(os.date("%Y年%m月%d日"), "中文日期")
        emit(os.date("%Y%m%d"), "紧凑日期")
    elseif input == "zztime" then
        emit(os.date("%H:%M"), "时间")
        emit(os.date("%H:%M:%S"), "含秒")
    elseif input == "zzweek" then
        local days = { "星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六" }
        emit(days[os.date("*t").wday], "星期")
    elseif input == "zziso" then
        emit(iso_datetime(), "本地时区")
        emit(os.date("!%Y-%m-%dT%H:%M:%SZ"), "UTC")
    else
        local hex = input:match("^zzuni([0-9a-f]+)$")
        if hex and #hex <= 6 then
            local code = tonumber(hex, 16)
            if code >= 0x20 and code <= 0x10FFFF and (code < 0xD800 or code > 0xDFFF) then
                emit(utf8.char(code), string.format("U+%04X", code))
            end
        end

        local number, unit = input:match("^zzunit(%-?%d+%.?%d*)([a-z]+)$")
        if number and #number <= 15 then
            local value = tonumber(number)
            for _, conversion in ipairs(units[unit] or {}) do
                emit(string.format("%.9g %s", value * conversion[1], conversion[2]), "单位换算")
            end
            if unit == "c" then
                emit(string.format("%.9g °F", value * 9 / 5 + 32), "华氏温度")
            elseif unit == "f" then
                emit(string.format("%.9g °C", (value - 32) * 5 / 9), "摄氏温度")
            end
        end
    end
end

return translate
