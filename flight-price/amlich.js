/* amlich.js: lịch âm Việt Nam tính tại chỗ, không cần mạng.
 * Thuật toán của Hồ Ngọc Đức (Âm lịch Việt Nam), múi giờ UTC+7.
 * Viết theo ES5 để chạy được cả trên trình duyệt của Kindle.
 * Dùng chung cho trang web (window.AmLich) và test Node (module.exports).
 * am_lich.py là bản Python của cùng thuật toán, cho bot email.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AmLich = factory();
}(this, function () {
  'use strict';
  var TZ = 7;
  var PI = Math.PI;

  function INT(d) { return Math.floor(d); }

  function jdFromDate(dd, mm, yy) {
    var a = INT((14 - mm) / 12);
    var y = yy + 4800 - a;
    var m = mm + 12 * a - 3;
    var jd = dd + INT((153 * m + 2) / 5) + 365 * y + INT(y / 4) - INT(y / 100) + INT(y / 400) - 32045;
    if (jd < 2299161) jd = dd + INT((153 * m + 2) / 5) + 365 * y + INT(y / 4) - 32083;
    return jd;
  }

  function jdToDate(jd) {
    var a, b, c;
    if (jd > 2299160) {
      a = jd + 32044;
      b = INT((4 * a + 3) / 146097);
      c = a - INT((b * 146097) / 4);
    } else {
      b = 0;
      c = jd + 32082;
    }
    var d = INT((4 * c + 3) / 1461);
    var e = c - INT((1461 * d) / 4);
    var m = INT((5 * e + 2) / 153);
    var day = e - INT((153 * m + 2) / 5) + 1;
    var month = m + 3 - 12 * INT(m / 10);
    var year = b * 100 + d - 4800 + INT(m / 10);
    return [day, month, year];
  }

  // Thời điểm sóc (trăng mới) thứ k tính từ 1/1/1900, theo ngày Julius.
  function newMoon(k) {
    var T = k / 1236.85;
    var T2 = T * T, T3 = T2 * T, dr = PI / 180;
    var Jd1 = 2415020.75933 + 29.53058868 * k + 0.0001178 * T2 - 0.000000155 * T3;
    Jd1 = Jd1 + 0.00033 * Math.sin((166.56 + 132.87 * T - 0.009173 * T2) * dr);
    var M = 359.2242 + 29.10535608 * k - 0.0000333 * T2 - 0.00000347 * T3;
    var Mpr = 306.0253 + 385.81691806 * k + 0.0107306 * T2 + 0.00001236 * T3;
    var F = 21.2964 + 390.67050646 * k - 0.0016528 * T2 - 0.00000239 * T3;
    var C1 = (0.1734 - 0.000393 * T) * Math.sin(M * dr) + 0.0021 * Math.sin(2 * dr * M);
    C1 = C1 - 0.4068 * Math.sin(Mpr * dr) + 0.0161 * Math.sin(dr * 2 * Mpr);
    C1 = C1 - 0.0004 * Math.sin(dr * 3 * Mpr);
    C1 = C1 + 0.0104 * Math.sin(dr * 2 * F) - 0.0051 * Math.sin(dr * (M + Mpr));
    C1 = C1 - 0.0074 * Math.sin(dr * (M - Mpr)) + 0.0004 * Math.sin(dr * (2 * F + M));
    C1 = C1 - 0.0004 * Math.sin(dr * (2 * F - M)) - 0.0006 * Math.sin(dr * (2 * F + Mpr));
    C1 = C1 + 0.0010 * Math.sin(dr * (2 * F - Mpr)) + 0.0005 * Math.sin(dr * (2 * Mpr + M));
    var deltat;
    if (T < -11) deltat = 0.001 + 0.000839 * T + 0.0002261 * T2 - 0.00000845 * T3 - 0.000000081 * T * T3;
    else deltat = -0.000278 + 0.000265 * T + 0.000262 * T2;
    return Jd1 + C1 - deltat;
  }

  // Kinh độ mặt trời (radian, 0..2π) tại ngày Julius jdn (UT).
  function sunLongitudeRad(jdn) {
    var T = (jdn - 2451545.0) / 36525;
    var T2 = T * T, dr = PI / 180;
    var M = 357.52910 + 35999.05030 * T - 0.0001559 * T2 - 0.00000048 * T * T2;
    var L0 = 280.46645 + 36000.76983 * T + 0.0003032 * T2;
    var DL = (1.914600 - 0.004817 * T - 0.000014 * T2) * Math.sin(dr * M);
    DL = DL + (0.019993 - 0.000101 * T) * Math.sin(dr * 2 * M) + 0.000290 * Math.sin(dr * 3 * M);
    var L = (L0 + DL) * dr;
    L = L - PI * 2 * INT(L / (PI * 2));
    return L;
  }

  function getNewMoonDay(k, tz) { return INT(newMoon(k) + 0.5 + tz / 24); }
  function getSunLongitude(dayNumber, tz) { return INT(sunLongitudeRad(dayNumber - 0.5 - tz / 24) / PI * 6); }

  function getLunarMonth11(yy, tz) {
    var off = jdFromDate(31, 12, yy) - 2415021;
    var k = INT(off / 29.530588853);
    var nm = getNewMoonDay(k, tz);
    if (getSunLongitude(nm, tz) >= 9) nm = getNewMoonDay(k - 1, tz);
    return nm;
  }

  function getLeapMonthOffset(a11, tz) {
    var k = INT((a11 - 2415021.076998695) / 29.530588853 + 0.5);
    var last, i = 1;
    var arc = getSunLongitude(getNewMoonDay(k + i, tz), tz);
    do {
      last = arc;
      i++;
      arc = getSunLongitude(getNewMoonDay(k + i, tz), tz);
    } while (arc !== last && i < 14);
    return i - 1;
  }

  // Dương lịch -> âm lịch: {day, month, year, leap, monthDays, jd}
  function solarToLunar(dd, mm, yy, tz) {
    if (tz === undefined) tz = TZ;
    var dayNumber = jdFromDate(dd, mm, yy);
    var k = INT((dayNumber - 2415021.076998695) / 29.530588853);
    var monthStart = getNewMoonDay(k + 1, tz);
    if (monthStart > dayNumber) monthStart = getNewMoonDay(k, tz);
    var a11 = getLunarMonth11(yy, tz), b11 = a11, lunarYear;
    if (a11 >= monthStart) {
      lunarYear = yy;
      a11 = getLunarMonth11(yy - 1, tz);
    } else {
      lunarYear = yy + 1;
      b11 = getLunarMonth11(yy + 1, tz);
    }
    var lunarDay = dayNumber - monthStart + 1;
    var diff = INT((monthStart - a11) / 29);
    var lunarLeap = false;
    var lunarMonth = diff + 11;
    if (b11 - a11 > 365) {
      var leapMonthDiff = getLeapMonthOffset(a11, tz);
      if (diff >= leapMonthDiff) {
        lunarMonth = diff + 10;
        if (diff === leapMonthDiff) lunarLeap = true;
      }
    }
    if (lunarMonth > 12) lunarMonth = lunarMonth - 12;
    if (lunarMonth >= 11 && diff < 4) lunarYear -= 1;
    var nextStart = getNewMoonDay(INT((monthStart - 2415021.076998695) / 29.530588853 + 0.5) + 1, tz);
    return { day: lunarDay, month: lunarMonth, year: lunarYear, leap: lunarLeap,
             monthDays: nextStart - monthStart, jd: dayNumber };
  }

  // Âm lịch -> dương lịch: [ngày, tháng, năm], hoặc null nếu không có tháng nhuận đó.
  function lunarToSolar(lunarDay, lunarMonth, lunarYear, lunarLeap, tz) {
    if (tz === undefined) tz = TZ;
    var a11, b11;
    if (lunarMonth < 11) {
      a11 = getLunarMonth11(lunarYear - 1, tz);
      b11 = getLunarMonth11(lunarYear, tz);
    } else {
      a11 = getLunarMonth11(lunarYear, tz);
      b11 = getLunarMonth11(lunarYear + 1, tz);
    }
    var k = INT(0.5 + (a11 - 2415021.076998695) / 29.530588853);
    var off = lunarMonth - 11;
    if (off < 0) off += 12;
    if (b11 - a11 > 365) {
      var leapOff = getLeapMonthOffset(a11, tz);
      var leapMonth = leapOff - 2;
      if (leapMonth < 0) leapMonth += 12;
      if (lunarLeap && lunarMonth !== leapMonth) return null;
      if (lunarLeap || off >= leapOff) off += 1;
    } else if (lunarLeap) {
      return null;
    }
    var monthStart = getNewMoonDay(k + off, tz);
    return jdToDate(monthStart + lunarDay - 1);
  }

  // Tháng nhuận của năm âm lịch (1..12), 0 nếu không nhuận.
  function leapMonthOf(lunarYear, tz) {
    for (var m = 1; m <= 12; m++) if (lunarToSolar(1, m, lunarYear, true, tz)) return m;
    return 0;
  }

  // ----- Can chi, tiết khí, giờ hoàng đạo -----------------------------------
  var CAN = ['Giáp', 'Ất', 'Bính', 'Đinh', 'Mậu', 'Kỷ', 'Canh', 'Tân', 'Nhâm', 'Quý'];
  var CHI = ['Tý', 'Sửu', 'Dần', 'Mão', 'Thìn', 'Tỵ', 'Ngọ', 'Mùi', 'Thân', 'Dậu', 'Tuất', 'Hợi'];
  var THANG = ['Giêng', 'Hai', 'Ba', 'Tư', 'Năm', 'Sáu', 'Bảy', 'Tám', 'Chín', 'Mười', 'Mười một', 'Chạp'];
  var TIET_KHI = ['Xuân phân', 'Thanh minh', 'Cốc vũ', 'Lập hạ', 'Tiểu mãn', 'Mang chủng',
    'Hạ chí', 'Tiểu thử', 'Đại thử', 'Lập thu', 'Xử thử', 'Bạch lộ',
    'Thu phân', 'Hàn lộ', 'Sương giáng', 'Lập đông', 'Tiểu tuyết', 'Đại tuyết',
    'Đông chí', 'Tiểu hàn', 'Đại hàn', 'Lập xuân', 'Vũ thủy', 'Kinh trập'];
  var GIO_HD = ['110100101100', '001101001011', '110011010010', '101100110100', '001011001101', '010010110011'];
  var THU = ['Chủ nhật', 'Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy'];

  function canChiYear(y) { return CAN[(y + 6) % 10] + ' ' + CHI[(y + 8) % 12]; }
  function canChiMonth(m, y) { return CAN[(y * 12 + m + 3) % 10] + ' ' + CHI[(m + 1) % 12]; }
  function canChiDay(jd) { return CAN[(jd + 9) % 10] + ' ' + CHI[(jd + 1) % 12]; }
  function weekday(jd) { return (jd + 1) % 7; } // 0 = Chủ nhật

  // Tiết khí của ngày (chỉ số trong TIET_KHI), tính lúc hết ngày (24 giờ giờ VN),
  // nên ngày có thời khắc giao tiết là ngày bắt đầu tiết đó.
  function tietKhiIndex(jd, tz) {
    if (tz === undefined) tz = TZ;
    return INT(sunLongitudeRad(jd + 0.5 - tz / 24) / PI * 12);
  }
  // Ngày bắt đầu tiết khí: tiết của hôm nay khác hôm qua.
  function tietKhiStarts(jd, tz) { return tietKhiIndex(jd, tz) !== tietKhiIndex(jd - 1, tz); }

  function gioHoangDao(jd) {
    var bits = GIO_HD[((jd + 1) % 12) % 6], out = [];
    for (var i = 0; i < 12; i++) {
      if (bits.charAt(i) === '1') {
        var from = (i * 2 + 23) % 24, to = (i * 2 + 1) % 24;
        out.push({ chi: CHI[i], from: from, to: to });
      }
    }
    return out;
  }

  function monthName(m, leap) { return 'tháng ' + THANG[m - 1] + (leap ? ' nhuận' : ''); }
  function dayName(d) { return d === 15 ? 'Rằm' : (d <= 10 ? 'mùng ' + d : String(d)); }

  // ----- Ngày lễ --------------------------------------------------------------
  // off: ngày nghỉ lễ chính thức. major: báo trước sớm hơn trong email.
  var SOLAR_HOLIDAYS = [
    [1, 1, 'Tết Dương lịch', true],
    [3, 2, 'Ngày thành lập Đảng Cộng sản Việt Nam', false],
    [14, 2, 'Lễ Tình nhân', false],
    [8, 3, 'Quốc tế Phụ nữ', false],
    [30, 4, 'Ngày Giải phóng miền Nam', true],
    [1, 5, 'Quốc tế Lao động', true],
    [19, 5, 'Ngày sinh Chủ tịch Hồ Chí Minh', false],
    [1, 6, 'Quốc tế Thiếu nhi', false],
    [28, 6, 'Ngày Gia đình Việt Nam', false],
    [27, 7, 'Ngày Thương binh Liệt sĩ', false],
    [2, 9, 'Quốc khánh', true],
    [10, 10, 'Ngày Giải phóng Thủ đô', false],
    [20, 10, 'Ngày Phụ nữ Việt Nam', false],
    [20, 11, 'Ngày Nhà giáo Việt Nam', false],
    [22, 12, 'Ngày thành lập Quân đội Nhân dân', false],
    [24, 12, 'Đêm Giáng sinh', false],
    [25, 12, 'Lễ Giáng sinh', false]
  ];
  // [ngày, tháng âm, tên, nghỉ lễ, quan trọng]
  var LUNAR_HOLIDAYS = [
    [1, 1, 'Tết Nguyên đán (mùng 1)', true, true],
    [2, 1, 'Tết Nguyên đán (mùng 2)', true, false],
    [3, 1, 'Tết Nguyên đán (mùng 3)', true, false],
    [15, 1, 'Tết Nguyên tiêu (Rằm tháng Giêng)', false, true],
    [3, 3, 'Tết Hàn thực', false, false],
    [10, 3, 'Giỗ tổ Hùng Vương', true, true],
    [15, 4, 'Lễ Phật đản', false, false],
    [5, 5, 'Tết Đoan ngọ', false, true],
    [15, 7, 'Lễ Vu Lan', false, true],
    [15, 8, 'Tết Trung thu', false, true],
    [23, 12, 'Ông Công Ông Táo về trời', false, true]
  ];

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function isoFromJd(jd) { var d = jdToDate(jd); return d[2] + '-' + pad(d[1]) + '-' + pad(d[0]); }

  // Ngày giỗ, ngày riêng: {name, day, month} theo âm lịch (tháng thường).
  // Tháng thiếu (29 ngày) thì ngày 30 tính vào ngày 29.
  function personalOn(info, personal) {
    var out = [];
    if (!personal || info.leap) return out;
    for (var i = 0; i < personal.length; i++) {
      var p = personal[i];
      var want = Math.min(p.day, info.monthDays);
      if (p.month === info.month && want === info.day) {
        out.push({ name: p.name, kind: 'personal', off: false, major: true });
      }
    }
    return out;
  }

  // Mọi sự kiện của một ngày dương lịch: ngày lễ, rằm, mùng một, tiết khí, ngày riêng.
  function eventsOn(dd, mm, yy, personal) {
    var info = solarToLunar(dd, mm, yy);
    var ev = [], i;
    for (i = 0; i < SOLAR_HOLIDAYS.length; i++) {
      var s = SOLAR_HOLIDAYS[i];
      if (s[0] === dd && s[1] === mm) ev.push({ name: s[2], kind: 'solar', off: s[3], major: s[3] });
    }
    if (!info.leap) {
      for (i = 0; i < LUNAR_HOLIDAYS.length; i++) {
        var l = LUNAR_HOLIDAYS[i];
        if (l[0] === info.day && l[1] === info.month) ev.push({ name: l[2], kind: 'lunar', off: l[3], major: l[4] });
      }
    }
    var tomorrow = solarToLunarJd(info.jd + 1);
    if (tomorrow.day === 1 && tomorrow.month === 1 && !tomorrow.leap) {
      ev.push({ name: 'Giao thừa (Tất niên)', kind: 'lunar', off: true, major: true });
    }
    if (tietKhiStarts(info.jd) && tietKhiIndex(info.jd) === 1) {
      ev.push({ name: 'Tết Thanh minh', kind: 'lunar', off: false, major: false });
    }
    ev = ev.concat(personalOn(info, personal));
    var hasNamed = ev.length > 0;
    if (info.day === 1) ev.push({ name: 'Mùng một ' + monthName(info.month, info.leap), kind: 'moon', off: false, major: false, quiet: hasNamed });
    if (info.day === 15) ev.push({ name: 'Rằm ' + monthName(info.month, info.leap), kind: 'moon', off: false, major: false, quiet: hasNamed });
    return ev;
  }

  function solarToLunarJd(jd) { var d = jdToDate(jd); return solarToLunar(d[0], d[1], d[2]); }

  // Đầy đủ thông tin một ngày, cho trang chi tiết.
  function dayInfo(dd, mm, yy, personal) {
    var l = solarToLunar(dd, mm, yy);
    var tk = tietKhiIndex(l.jd);
    return {
      solar: [dd, mm, yy], iso: isoFromJd(l.jd), jd: l.jd, weekday: THU[weekday(l.jd)],
      lunar: l, lunarText: dayName(l.day) + ' ' + monthName(l.month, l.leap) + ' năm ' + canChiYear(l.year),
      canChi: { day: canChiDay(l.jd), month: l.leap ? canChiMonth(l.month, l.year) + ' (nhuận)' : canChiMonth(l.month, l.year), year: canChiYear(l.year) },
      tietKhi: TIET_KHI[tk], tietKhiStart: tietKhiStarts(l.jd),
      gioHoangDao: gioHoangDao(l.jd),
      events: eventsOn(dd, mm, yy, personal)
    };
  }

  function daysInMonth(m, y) { return jdFromDate(1, m === 12 ? 1 : m + 1, m === 12 ? y + 1 : y) - jdFromDate(1, m, y); }

  // Lưới tháng (tuần bắt đầu thứ hai): mảng các tuần, mỗi tuần 7 ô (null là ô trống).
  function monthGrid(m, y, personal) {
    var first = jdFromDate(1, m, y);
    var lead = (weekday(first) + 6) % 7;
    var n = daysInMonth(m, y), cells = [], i;
    for (i = 0; i < lead; i++) cells.push(null);
    for (i = 1; i <= n; i++) {
      var l = solarToLunar(i, m, y);
      cells.push({ day: i, lunar: l, events: eventsOn(i, m, y, personal), weekday: weekday(l.jd) });
    }
    while (cells.length % 7) cells.push(null);
    var weeks = [];
    for (i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
    return weeks;
  }

  // Các ngày có sự kiện từ ngày dd/mm/yy trở đi, trong days ngày.
  function upcoming(dd, mm, yy, days, personal) {
    var start = jdFromDate(dd, mm, yy), out = [];
    for (var jd = start; jd < start + days; jd++) {
      var d = jdToDate(jd);
      var ev = eventsOn(d[0], d[1], d[2], personal);
      if (ev.length) out.push({ solar: d, iso: isoFromJd(jd), inDays: jd - start, lunar: solarToLunarJd(jd), events: ev });
    }
    return out;
  }

  function nextTet(dd, mm, yy) {
    var l = solarToLunar(dd, mm, yy);
    var t = lunarToSolar(1, 1, l.year + 1, false);
    return { solar: t, inDays: jdFromDate(t[0], t[1], t[2]) - l.jd, year: l.year + 1, canChi: canChiYear(l.year + 1) };
  }

  return {
    TZ: TZ, CAN: CAN, CHI: CHI, THANG: THANG, TIET_KHI: TIET_KHI, THU: THU,
    SOLAR_HOLIDAYS: SOLAR_HOLIDAYS, LUNAR_HOLIDAYS: LUNAR_HOLIDAYS,
    jdFromDate: jdFromDate, jdToDate: jdToDate,
    solarToLunar: solarToLunar, lunarToSolar: lunarToSolar, leapMonthOf: leapMonthOf,
    canChiYear: canChiYear, canChiMonth: canChiMonth, canChiDay: canChiDay, weekday: weekday,
    tietKhiIndex: tietKhiIndex, tietKhiStarts: tietKhiStarts, gioHoangDao: gioHoangDao,
    monthName: monthName, dayName: dayName, eventsOn: eventsOn, dayInfo: dayInfo,
    daysInMonth: daysInMonth, monthGrid: monthGrid, upcoming: upcoming, nextTet: nextTet,
    isoFromJd: isoFromJd
  };
}));
