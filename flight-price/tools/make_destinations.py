#!/usr/bin/env python3
"""Write diem-den.json, the list of destinations the bot follows.

Kept as a script so the list is easy to read and change. Codes are the ones
Aviasales uses: a city code (BKK, SEL, TYO, LON...) covers all of that city's
airports. The season notes (mua_bao, dong_khach, ghi_chu) were written from
general knowledge and are marked as not checked against a source.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# code, name, country, group, lat, lon, storm/typhoon months, busy months, note
D = [
    ("SGN", "TP. Hồ Chí Minh", "Việt Nam", "vn", 10.776, 106.701, [], [1, 2], "Mùa mưa khoảng tháng 5 đến 11, mưa rào chiều; ít bão."),
    ("DAD", "Đà Nẵng", "Việt Nam", "vn", 16.054, 108.202, [9, 10, 11], [5, 6, 7, 8], "Mưa bão nhiều từ tháng 9 đến 12; hè đông khách, có lễ hội pháo hoa."),
    ("PQC", "Phú Quốc", "Việt Nam", "vn", 10.227, 103.964, [], [11, 12, 1, 2, 3, 4], "Đẹp nhất từ tháng 11 đến 4; mùa mưa, sóng phía tây từ tháng 5 đến 10."),
    ("CXR", "Nha Trang (Cam Ranh)", "Việt Nam", "vn", 12.238, 109.197, [10, 11], [5, 6, 7, 8], "Mưa nhiều từ tháng 9 đến 12; nắng đẹp từ tháng 2 đến 8."),
    ("DLI", "Đà Lạt", "Việt Nam", "vn", 11.940, 108.458, [], [1, 2, 6, 7, 12], "Mùa mưa khoảng tháng 5 đến 10; mùa khô se lạnh từ tháng 11 đến 4."),
    ("HUI", "Huế", "Việt Nam", "vn", 16.463, 107.590, [9, 10, 11], [4, 5, 6], "Mưa dầm, lũ từ tháng 9 đến 12; mùa hè rất nóng."),
    ("UIH", "Quy Nhơn", "Việt Nam", "vn", 13.776, 109.224, [9, 10, 11], [5, 6, 7, 8], "Mưa bão từ tháng 9 đến 12; biển đẹp từ tháng 3 đến 8."),
    ("VCS", "Côn Đảo", "Việt Nam", "vn", 8.683, 106.607, [], [3, 4, 5, 6, 7, 8], "Biển êm từ tháng 3 đến 6; mùa mưa, có lúc biển động từ tháng 7 đến 10."),
    ("VCA", "Cần Thơ", "Việt Nam", "vn", 10.045, 105.747, [], [1, 2], "Mùa nước nổi khoảng tháng 8 đến 11; mùa khô từ tháng 12 đến 4."),
    ("BMV", "Buôn Ma Thuột", "Việt Nam", "vn", 12.668, 108.038, [], [3, 11, 12], "Mùa mưa khoảng tháng 5 đến 10; mùa thu hoạch cà phê cuối năm."),
    ("BKK", "Bangkok", "Thái Lan", "intl", 13.756, 100.502, [], [11, 12, 1, 2, 4], "Mát và khô từ tháng 11 đến 2; Tết té nước Songkran giữa tháng 4; mưa từ tháng 5 đến 10."),
    ("SIN", "Singapore", "Singapore", "intl", 1.352, 103.820, [], [6, 7, 12], "Nóng ẩm quanh năm; mưa nhiều từ tháng 11 đến 1."),
    ("KUL", "Kuala Lumpur", "Malaysia", "intl", 3.139, 101.687, [], [6, 7, 12], "Nóng ẩm quanh năm; mưa nhiều tháng 3 đến 4 và 10 đến 11."),
    ("DPS", "Bali", "Indonesia", "intl", -8.650, 115.217, [], [7, 8, 12], "Mùa khô từ tháng 4 đến 10; mùa mưa từ tháng 11 đến 3."),
    ("MNL", "Manila", "Philippines", "intl", 14.599, 120.984, [7, 8, 9, 10], [12, 3, 4], "Bão nhiều từ tháng 7 đến 10; mùa khô từ tháng 12 đến 5."),
    ("REP", "Siem Reap (Angkor)", "Campuchia", "intl", 13.367, 103.845, [], [11, 12, 1, 2], "Mát và khô từ tháng 11 đến 2; nóng nhất tháng 4; mưa từ tháng 5 đến 10."),
    ("LPQ", "Luang Prabang", "Lào", "intl", 19.886, 102.135, [], [11, 12, 1, 2], "Mùa khô mát từ tháng 11 đến 2; khói đốt nương tháng 3 đến 4; mưa từ tháng 5 đến 10."),
    ("TPE", "Đài Bắc", "Đài Loan", "intl", 25.033, 121.565, [7, 8, 9], [1, 2, 10, 11], "Bão từ tháng 7 đến 9; mưa phùn mùa đông, mưa mai tháng 5 đến 6."),
    ("HKG", "Hồng Kông", "Hồng Kông", "intl", 22.319, 114.169, [6, 7, 8, 9], [10, 11, 12], "Bão từ tháng 6 đến 9; thu và đầu đông khô, đẹp trời."),
    ("SEL", "Seoul", "Hàn Quốc", "intl", 37.566, 126.978, [8], [4, 10, 11], "Hoa anh đào đầu tháng 4, lá đỏ tháng 10 đến 11; mưa dầm tháng 7; đông rất lạnh."),
    ("PUS", "Busan", "Hàn Quốc", "intl", 35.180, 129.075, [8, 9], [4, 7, 8, 10], "Hoa anh đào cuối tháng 3; bãi biển đông vào hè; bão tháng 8 đến 9."),
    ("TYO", "Tokyo", "Nhật Bản", "intl", 35.676, 139.650, [8, 9, 10], [3, 4, 11], "Hoa anh đào cuối tháng 3 đến đầu tháng 4; mưa tháng 6; bão tháng 8 đến 10; lá đỏ tháng 11."),
    ("OSA", "Osaka", "Nhật Bản", "intl", 34.694, 135.502, [8, 9], [3, 4, 11], "Hoa anh đào cuối tháng 3 đến đầu tháng 4; mưa tháng 6; lá đỏ tháng 11 ở Kyoto gần đó."),
    ("SHA", "Thượng Hải", "Trung Quốc", "intl", 31.230, 121.474, [7, 8, 9], [4, 5, 10], "Mưa mai tháng 6 đến 7; bão tháng 7 đến 9; dịp lễ 1/5 và 1/10 rất đông."),
    ("DXB", "Dubai", "UAE", "intl", 25.204, 55.270, [], [11, 12, 1, 2, 3], "Rất nóng từ tháng 6 đến 9; dễ chịu từ tháng 11 đến 3."),
    ("DEL", "New Delhi", "Ấn Độ", "intl", 28.614, 77.209, [], [10, 11, 2, 3], "Nóng gắt tháng 4 đến 6; mưa gió mùa tháng 7 đến 9; khói mù tháng 11 đến 1."),
    ("SYD", "Sydney", "Úc", "intl", -33.869, 151.209, [], [12, 1, 2], "Mùa ngược với Việt Nam: hè tháng 12 đến 2, đông tháng 6 đến 8."),
    ("MEL", "Melbourne", "Úc", "intl", -37.814, 144.963, [], [12, 1, 2, 3], "Mùa ngược với Việt Nam; thời tiết đổi nhanh trong ngày."),
    ("PAR", "Paris", "Pháp", "intl", 48.857, 2.352, [], [6, 7, 8, 12], "Hè đông khách; xuân tháng 4 đến 5 và thu tháng 9 đến 10 dễ chịu; đông lạnh."),
    ("LON", "London", "Anh", "intl", 51.507, -0.128, [], [6, 7, 8, 12], "Mưa rải rác quanh năm; hè dài ngày; đông tối sớm."),
    ("FRA", "Frankfurt", "Đức", "intl", 50.110, 8.682, [], [6, 7, 8, 12], "Chợ Giáng sinh tháng 12; đông lạnh; hè ấm."),
]


def main():
    out = {
        "origin": "HAN",
        "origin_name": "Hà Nội (Nội Bài)",
        "season_note": "Mùa bão, mùa đông khách và ghi chú là ghi theo hiểu biết chung, chưa kiểm với nguồn nào.",
        "destinations": [
            {"code": c, "name": n, "country": k, "group": g, "lat": la, "lon": lo,
             "mua_bao": b, "dong_khach": dk, "ghi_chu": note}
            for c, n, k, g, la, lo, b, dk, note in D
        ],
    }
    path = os.path.join(ROOT, "diem-den.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{path}: {len(D)} destinations")


if __name__ == "__main__":
    main()
