SEAT_BASIS = {"voivode": "ustawa o wojewodzie i administracji rządowej w województwie",
              "marshal": "ustawa o samorządzie województwa"}
SEATS = {
    "Warszawa": ("voivode", "marshal"), "Wrocław": ("voivode", "marshal"), "Bydgoszcz": ("voivode",), "Toruń": ("marshal",),
    "Lublin": ("voivode", "marshal"), "Gorzów Wielkopolski": ("voivode",), "Zielona Góra": ("marshal",),
    "Łódź": ("voivode", "marshal"), "Kraków": ("voivode", "marshal"), "Opole": ("voivode", "marshal"),
    "Rzeszów": ("voivode", "marshal"), "Białystok": ("voivode", "marshal"), "Gdańsk": ("voivode", "marshal"),
    "Katowice": ("voivode", "marshal"), "Kielce": ("voivode", "marshal"), "Olsztyn": ("voivode", "marshal"),
    "Poznań": ("voivode", "marshal"), "Szczecin": ("voivode", "marshal"),
}


def seat_role(name: str) -> str | None:
    roles = SEATS.get(name)
    return None if roles is None else roles[0] if len(roles) == 1 else "both"
