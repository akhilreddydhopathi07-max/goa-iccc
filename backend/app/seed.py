"""Synthetic but realistic Goa data for the demo build. Clearly synthetic: no real persons or records."""
import hashlib
import math
import random
from datetime import date, datetime, timedelta

from pathlib import Path

import fitz  # PyMuPDF
from sqlalchemy import insert

from .ai.risk_model import festival
from .ai.weather import climatology
from .models import (Asset, AssetTransfer, KitRequirement, Media, Premises, WaterPoint, Attendance, BackupJob, CallRecord, Deployment, Document, EarlyWarning, Employee,
                     Incident, IncidentEvent, Inspection, Integration, LeaveRequest, MaintenanceRecord, MigrationBatch,
                     NocApplication, Notification, PlanFile, ProcurementRequest, SocialSignal, Station, TrainingRecord,
                     User, WorkOrder, Zone)
from .security import hash_password

R = random.Random(42)
DEMO_PASSWORD = "Goa@2026"

ZONES = [("NZ", "North Zone, Panaji", "Divisional Officer"), ("CZ", "Central Zone, Ponda", "Deputy Director (Fire Service)"),
         ("SZ", "South Zone, Margao", "Deputy Director (Fire Service)")]
# code, name, zone, lat, lon, base incidents/day
STATIONS = [
    ("HQ", "Headquarters, St. Inez", "NZ", 15.4925, 73.8190, 0.0),
    ("PNJ", "Panaji", "NZ", 15.4989, 73.8278, 1.35), ("VSC", "Vasco", "NZ", 15.3982, 73.8113, 1.05),
    ("MPS", "Mapusa", "NZ", 15.5937, 73.8142, 1.15), ("PRN", "Pernem", "NZ", 15.7230, 73.7960, 0.45),
    ("PLR", "Pilerne", "NZ", 15.5330, 73.7990, 0.6), ("PRV", "Porvorim", "NZ", 15.5320, 73.8250, 0.75),
    ("PND", "Ponda", "CZ", 15.4027, 74.0078, 0.95), ("VLP", "Valpoi", "CZ", 15.5320, 74.1360, 0.45),
    ("BCH", "Bicholim", "CZ", 15.5880, 73.9490, 0.6), ("KND", "Kundaim", "CZ", 15.4560, 73.9750, 0.5),
    ("OLG", "Old Goa", "CZ", 15.5010, 73.9120, 0.5), ("MRG", "Margao", "SZ", 15.2832, 73.9862, 1.55),
    ("CRC", "Curchorem", "SZ", 15.2630, 74.1080, 0.5), ("CNC", "Canacona", "SZ", 15.0100, 74.0480, 0.45),
    ("CNL", "Cuncolim", "SZ", 15.1770, 73.9940, 0.45), ("VRN", "Verna", "SZ", 15.3580, 73.9300, 0.7),
]
FOREST = {"VLP", "CNC", "BCH", "PRN", "CRC"}
INDUSTRIAL = {"VRN", "KND", "PLR", "CNL"}

FIRST = ["Rohan", "Sanjay", "Prakash", "Vishal", "Anil", "Suresh", "Mahesh", "Dattaram", "Ganesh", "Rajesh", "Nilesh",
         "Santosh", "Vinod", "Sameer", "Ashwin", "Pravin", "Uday", "Shailesh", "Damodar", "Gurudas", "Joaquim", "Francis",
         "Agnelo", "Savio", "Rui", "Melwyn", "Cajetan", "Anthony", "Clifford", "Neville", "Shubham", "Akshay", "Omkar",
         "Siddhesh", "Pooja", "Sneha", "Priya", "Shweta", "Maria", "Fatima", "Swati", "Kavita", "Deepa", "Rekha"]
LAST = ["Naik", "Gaonkar", "Fernandes", "D'Souza", "Kamat", "Parab", "Desai", "Rodrigues", "Shirodkar", "Sawant", "Gawas",
        "Velip", "Pereira", "Dias", "Kerkar", "Prabhu", "Shetye", "Harmalkar", "Malik", "Gauns", "Colaco", "Furtado",
        "Mandrekar", "Chodankar", "Volvoikar", "Bandodkar", "Raikar", "Phadte", "Salgaonkar", "Morajkar", "Costa", "Gomes"]

RANKS = [("Station Fire Officer", 1), ("Sub Officer", 2), ("Leading Fireman", 4), ("Driver Operator", 6), ("Fireman", 16)]

VEHICLES = [("Water Tender", "Tata LPT 1613 WT"), ("Fire Tender", "Ashok Leyland 1616 FT"),
            ("Emergency Rescue Tender", "Tata 1512 ERT"), ("Quick Response Vehicle", "Mahindra Bolero QRV"),
            ("Water Bowser", "Tata 2518 Bowser"), ("Foam Tender", "Ashok Leyland Foam"),
            ("Turntable Ladder", "Magirus TTL 32 m"), ("Hydraulic Platform", "Bronto HP 42 m"),
            ("Fire Motor Cycle", "Bajaj Mist Bike")]
EQUIPMENT = ["Breathing apparatus set", "Hydraulic rescue cutter", "Portable fire pump", "Thermal imaging camera",
             "Inflatable rescue boat", "Chain saw", "Gas leak detector", "Lighting tower", "Fire entry suit",
             "Delivery hose set", "First-aid kit"]
# Indicative carried-kit list per appliance (item, qty, essential) — to be confirmed with DFES stores (SME critical 1).
KIT = {
    "Water Tender": [("Breathing apparatus set", 2, True), ("Delivery hose set", 1, True), ("Portable fire pump", 1, False),
                     ("Thermal imaging camera", 1, False), ("First-aid kit", 1, True)],
    "Fire Tender": [("Breathing apparatus set", 2, True), ("Delivery hose set", 1, True), ("Thermal imaging camera", 1, False),
                    ("First-aid kit", 1, True)],
    "Emergency Rescue Tender": [("Hydraulic rescue cutter", 1, True), ("Chain saw", 1, True), ("Breathing apparatus set", 2, True),
                                ("Lighting tower", 1, False), ("Gas leak detector", 1, False), ("First-aid kit", 1, True)],
    "Quick Response Vehicle": [("Breathing apparatus set", 1, True), ("Gas leak detector", 1, False), ("First-aid kit", 1, True)],
    "Water Bowser": [("Delivery hose set", 1, True)],
    "Foam Tender": [("Breathing apparatus set", 2, True), ("Fire entry suit", 1, False), ("Delivery hose set", 1, True)],
    "Turntable Ladder": [("Breathing apparatus set", 2, True), ("First-aid kit", 1, True)],
    "Hydraulic Platform": [("Breathing apparatus set", 2, True), ("First-aid kit", 1, True)],
    "Fire Motor Cycle": [("First-aid kit", 1, True)],
}
EQUIP_SERVICE = {"Breathing apparatus set": "Cylinder hydro-test and mask fit check", "Thermal imaging camera": "Calibration and battery test",
                 "Hydraulic rescue cutter": "Hydraulic pressure test", "Portable fire pump": "Pump run test", "Chain saw": "Chain and engine service",
                 "Gas leak detector": "Sensor calibration", "Lighting tower": "Generator service", "Fire entry suit": "Seam and visor inspection",
                 "Delivery hose set": "Hose pressure test", "First-aid kit": "Contents check and restock", "Inflatable rescue boat": "Hull and outboard service"}

FIRE_TYPES_W = [("Building fire", 10), ("Residential fire", 14), ("Commercial fire", 9), ("Industrial fire", 4),
                ("Vehicle fire", 8), ("Grass / bush fire", 20), ("Forest fire", 3), ("LPG / gas leak", 6),
                ("Electrical fire", 10)]
RESCUE_TYPES_W = [("Road accident rescue", 10), ("Water rescue", 6), ("Tree fall", 12), ("Animal rescue", 7),
                  ("Building collapse", 1), ("Landslide", 1), ("Other emergency", 8)]
CAUSES = {"Grass / bush fire": ["Burning of dry grass", "Discarded cigarette", "Waste burning"],
          "Electrical fire": ["Short circuit", "Overloaded wiring", "Transformer fault"],
          "LPG / gas leak": ["Cylinder valve leak", "Regulator failure"],
          "Vehicle fire": ["Fuel leak", "Electrical short in vehicle"],
          "default": ["Short circuit", "Unattended cooking", "Under investigation", "Firecrackers", "Welding sparks"]}

PLACES = {"PNJ": ["18th June Road", "Miramar", "Altinho", "Fontainhas", "Patto Plaza", "Caranzalem"],
          "VSC": ["Baina", "Mormugao Port", "Chicalim", "Sada", "Vaddem"], "MPS": ["Mapusa Market", "Karaswada", "Duler", "Guirim"],
          "PRN": ["Mandrem", "Morjim", "Arambol", "Dhargal"], "PLR": ["Pilerne Industrial Estate", "Saligao", "Calangute", "Candolim"],
          "PRV": ["Alto Porvorim", "O Coqueiro", "Sangolda", "Socorro"], "PND": ["Ponda Market", "Farmagudi", "Kurti", "Bethora"],
          "VLP": ["Valpoi Market", "Mhadei forest edge", "Nagargao", "Thane"], "BCH": ["Bicholim Market", "Sanquelim", "Mayem", "Navelim (Bicholim)"],
          "KND": ["Kundaim Industrial Estate", "Marcel", "Priol"], "OLG": ["Old Goa", "Ribandar", "Corlim", "Banastarim"],
          "MRG": ["Margao Market", "Fatorda", "Aquem", "Navelim", "Benaulim"], "CRC": ["Curchorem", "Sanvordem", "Kakoda"],
          "CNC": ["Chaudi", "Palolem", "Agonda", "Cotigao"], "CNL": ["Cuncolim Industrial Estate", "Velim", "Assolna"],
          "VRN": ["Verna Industrial Estate", "Nuvem", "Cortalim", "Dabolim"]}


def name():
    return f"{R.choice(FIRST)} {R.choice(LAST)}"


def wchoice(pairs):
    tot = sum(w for _, w in pairs)
    x = R.uniform(0, tot)
    for v, w in pairs:
        x -= w
        if x <= 0:
            return v
    return pairs[-1][0]


def poisson(lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= R.random()
        if p <= L:
            return k
        k += 1


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ plan PDFs
def make_plan_pdf(spec: dict) -> bytes:
    doc = fitz.open()
    W, H = 842, 595  # A4 landscape
    nsheets = 2 if spec.get("omit_section") else 3
    # Sheet 1: site plan
    p = doc.new_page(width=W, height=H)
    p.insert_text((30, 34), f"SITE PLAN — {spec['name'].upper()}", fontsize=14)
    p.insert_text((30, 52), f"Survey No. {spec['survey']}, {spec['village']}, Goa", fontsize=9)
    p.draw_rect(fitz.Rect(120, 90, 620, 470), color=(0, 0, 0), width=1.2)  # plot
    p.draw_rect(fitz.Rect(120 + spec['setback'] * 18, 90 + spec['setback'] * 18, 620 - spec['setback'] * 18, 470 - spec['setback'] * 18),
                color=(0.8, 0.1, 0.1), width=1.5, fill=(0.97, 0.9, 0.9))
    p.insert_text((300, 285), "PROPOSED BUILDING", fontsize=11)
    p.draw_rect(fitz.Rect(120, 490, 620, 540), color=(0.3, 0.3, 0.3), fill=(0.9, 0.9, 0.9))
    p.insert_text((250, 520), f"EXISTING ROAD {spec['road']:.2f} M WIDE", fontsize=11)
    for txt, pos in ((f"{spec['setback']:.2f} M", (360, 105)), (f"{spec['setback']:.2f} M", (125, 285)),
                     (f"{spec['setback']:.2f} M", (560, 285)), (f"{spec['setback']:.2f} M", (360, 465))):
        p.insert_text(pos, txt, fontsize=8, color=(0, 0, 0.6))
    p.insert_text((650, 120), f"PLOT AREA: {spec['plot']:,} SQ.M", fontsize=9)
    p.insert_text((650, 136), f"OCCUPANCY: {spec['use']}", fontsize=9)
    if spec.get("ground_use"):
        p.insert_text((650, 168), f"GROUND FLOOR: {spec['ground_use']}", fontsize=9, color=(0.7, 0, 0))
    if spec.get("hydrant"):
        for x in (140, 600):
            p.draw_circle((x, 110), 5, color=(0.8, 0, 0), fill=(0.8, 0, 0))
        p.insert_text((650, 152), "YARD HYDRANTS (RED) AS SHOWN", fontsize=9)
    if spec.get("scale", True):
        p.insert_text((650, 560), "SCALE 1:200", fontsize=10)
    p.insert_text((650, 576), f"SHEET 1 OF {nsheets}", fontsize=8)
    # Sheet 2: typical floor plan
    p = doc.new_page(width=W, height=H)
    p.insert_text((30, 34), "TYPICAL FLOOR PLAN (1ST TO TOP FLOOR)", fontsize=14)
    p.draw_rect(fitz.Rect(80, 80, 760, 480), color=(0, 0, 0), width=1.2)
    p.draw_rect(fitz.Rect(80, 250, 760, 310), color=(0.4, 0.4, 0.4))
    p.insert_text((330, 284), f"CORRIDOR 1.50 M WIDE — MAX TRAVEL DISTANCE {spec['travel']} M", fontsize=9)
    for i in range(spec['stairs']):
        x = 100 if i == 0 else 640
        p.draw_rect(fitz.Rect(x, 90, x + 110, 200), color=(0, 0, 0.7), width=1.4, fill=(0.9, 0.93, 1))
        p.insert_text((x + 6, 140), f"STAIRCASE {i + 1}", fontsize=9)
        p.insert_text((x + 6, 154), f"{spec['stair_w']:.2f} M WIDE", fontsize=9)
    for k in range(4):
        p.draw_rect(fitz.Rect(230 + k * 100, 90, 320 + k * 100, 240), color=(0, 0, 0))
        p.insert_text((240 + k * 100, 170), f"FLAT {k + 1}", fontsize=9)
        p.insert_text((240 + k * 100, 236), "D 1.00 M", fontsize=7)
    p.insert_text((90, 520), "LEGEND / FIRE PROTECTION:", fontsize=10)
    y = 536
    for flag, txt in (("riser", "WET RISER 100 MM DIA WITH LANDING VALVE ON EVERY FLOOR"),
                      ("alarm", "MANUAL CALL POINTS & SMOKE DETECTORS ON ALL FLOORS"),
                      ("ext", "ABC TYPE FIRE EXTINGUISHERS NEAR STAIRCASES"),
                      ("sign", "ILLUMINATED EXIT SIGNAGE ALONG ESCAPE ROUTES"),
                      ("lift", "FIRE LIFT WITH PRESSURISED LOBBY"),
                      ("sprinkler", "AUTOMATIC SPRINKLERS IN ALL FLOORS AND BASEMENT")):
        if spec.get(flag):
            p.insert_text((90, y), "• " + txt, fontsize=8)
            y += 12
    if spec.get("scale", True):
        p.insert_text((650, 560), "SCALE 1:100", fontsize=10)
    p.insert_text((650, 576), f"SHEET 2 OF {nsheets}", fontsize=8)
    if spec.get("omit_section"):
        return doc.tobytes()
    # Sheet 3: section
    p = doc.new_page(width=W, height=H)
    p.insert_text((30, 34), "SECTION A-A", fontsize=14)
    fh = 380 / max(1, spec['floors'])
    for f in range(spec['floors']):
        p.draw_rect(fitz.Rect(250, 470 - (f + 1) * fh, 600, 470 - f * fh), color=(0, 0, 0))
        p.insert_text((260, 470 - f * fh - fh / 2), (f"GROUND FLOOR — {spec['ground_use']}" if spec.get("ground_use") else "GROUND FLOOR") if f == 0 else f"FLOOR {f}", fontsize=7)
    if spec.get("basements"):
        p.draw_rect(fitz.Rect(250, 470, 600, 520), color=(0.3, 0.3, 0.3), fill=(0.92, 0.92, 0.92))
        p.insert_text((260, 500), "BASEMENT (PARKING)", fontsize=8)
    p.draw_line((640, 470), (640, 90))
    p.insert_text((650, 280), f"BUILDING HEIGHT {spec['height']:.2f} M", fontsize=10)
    if spec.get("terrace"):
        p.insert_text((250, 80), f"TERRACE FIRE TANK {spec['terrace']:,} L", fontsize=9)
    if spec.get("ugt"):
        p.insert_text((40, 540), f"U/G FIRE WATER TANK {spec['ugt']:,} L", fontsize=9)
    if spec.get("pump"):
        p.insert_text((40, 556), "FIRE PUMP ROOM: MAIN, DIESEL STANDBY & JOCKEY PUMPS", fontsize=9)
    if spec.get("refuge"):
        p.insert_text((610, 470 - 7 * fh), "REFUGE AREA", fontsize=8, color=(0.8, 0, 0))
    if spec.get("scale", True):
        p.insert_text((650, 560), "SCALE 1:100", fontsize=10)
    p.insert_text((650, 576), "SHEET 3 OF 3", fontsize=8)
    return doc.tobytes()


NOC_SPECS = [
    dict(name="Sea Breeze Residency", survey="112/3", village="Caranzalem", cat="Residential building (apartments) above 15 m",
         station="PNJ", height=22.5, floors=7, basements=1, plot=2400, road=4.5, setback=3.0, stairs=1, stair_w=1.2, travel=34,
         riser=True, alarm=True, ext=True, sign=False, lift=True, terrace=10000, ugt=50000, pump=True, hydrant=False, use="RESIDENTIAL A-4"),
    dict(name="Fatorda Business Centre", survey="45/1", village="Fatorda", cat="Office / business building",
         station="MRG", height=18.0, floors=6, basements=1, plot=3100, road=9.0, setback=6.0, stairs=2, stair_w=1.5, travel=28,
         riser=True, alarm=True, ext=True, sign=True, lift=True, sprinkler=True, terrace=10000, ugt=75000, pump=True, hydrant=True, use="BUSINESS E",
         omit_section=True, ground_use="RESTAURANT & RETAIL SHOPS"),
    dict(name="Verna Agro Foods Unit 2", survey="IDC/Plot L-24", village="Verna Industrial Estate", cat="Factory / industrial establishment",
         station="VRN", height=12.0, floors=2, basements=0, plot=5200, road=12.0, setback=7.5, stairs=2, stair_w=1.5, travel=52,
         riser=False, alarm=True, ext=True, sign=True, hydrant=True, use="INDUSTRIAL G"),
    dict(name="Calangute Bay Resort", survey="208/6", village="Calangute", cat="Hotel / lodging house",
         station="PLR", height=26.0, floors=8, basements=1, plot=6800, road=8.0, setback=6.0, stairs=2, stair_w=1.5, travel=30,
         riser=True, alarm=True, ext=True, sign=True, lift=True, sprinkler=True, terrace=10000, ugt=75000, pump=True, hydrant=True,
         refuge=False, use="HOTEL A-5"),
    dict(name="Mapusa Central Mall", survey="77/2", village="Mapusa", cat="Shopping mall / mercantile",
         station="MPS", height=16.5, floors=4, basements=2, plot=4100, road=7.0, setback=4.5, stairs=2, stair_w=1.8, travel=33,
         riser=True, alarm=True, ext=True, sign=True, lift=True, terrace=5000, ugt=75000, pump=True, hydrant=True, use="MERCANTILE F",
         scale=False),
    dict(name="Ponda Multispeciality Hospital", survey="301/4", village="Farmagudi", cat="Hospital / nursing home",
         station="PND", height=21.0, floors=6, basements=1, plot=5600, road=10.0, setback=6.0, stairs=2, stair_w=2.0, travel=26,
         riser=True, alarm=True, ext=True, sign=True, lift=True, sprinkler=True, terrace=10000, ugt=150000, pump=True, hydrant=True,
         use="INSTITUTIONAL C-1"),
]


def seed(db):
    # ---- zones, stations
    zones = {}
    for code, nm, head in ZONES:
        z = Zone(code=code, name=nm, head_designation=head)
        db.add(z)
        zones[code] = z
    db.flush()
    st = {}
    for code, nm, zc, lat, lon, _ in STATIONS:
        s = Station(code=code, name=nm, zone_id=zones[zc].id, lat=lat, lon=lon, is_hq=(code == "HQ"),
                    phone=f"0832-24{R.randint(10000, 99999)}")
        db.add(s)
        st[code] = s
    db.flush()
    base = {c: b for c, *_, b in STATIONS}
    ops = [s for c, s in st.items() if c != "HQ"]

    # ---- employees
    emp_n = 0
    employees = []
    today = date.today()
    for s in ops:
        for rank, n in RANKS:
            for _ in range(n + R.randint(0, 2 if n > 2 else 0)):
                emp_n += 1
                jd = date(R.randint(1996, 2023), R.randint(1, 12), R.randint(1, 28))
                e = Employee(emp_code=f"GFS{emp_n:04d}", hrms_id=f"HRMS-{100000 + emp_n}", name=name(), rank=rank,
                             station_id=s.id, phone=f"98{R.randint(10000000, 99999999)}", join_date=jd,
                             retirement_date=date(jd.year + R.randint(28, 35), jd.month, jd.day),
                             qualifications=R.sample(["Sub Officer Course (NFSC)", "Leading Fireman Course", "Heavy Vehicle Licence",
                                                      "BA Set Operator", "First Aid (St John)", "Water Rescue", "CBRN Awareness",
                                                      "Hazmat Operations", "Rope Rescue"], 2),
                             duty_status=R.choices(["on_duty", "off_duty", "under_training", "on_leave"], [40, 48, 6, 6])[0],
                             shift=R.choice("ABC"), lifecycle="active", hrms_synced_at=datetime.utcnow() - timedelta(hours=R.randint(1, 20)),
                             performance={"last_apar": R.choice(["Outstanding", "Very Good", "Good"]), "year": today.year - 1},
                             service_history=[{"from": jd.isoformat(), "station": s.name, "rank": "Fireman" if rank != "Station Fire Officer" else "Sub Officer"},
                                              {"from": date(min(today.year - 1, jd.year + 8), 1, 1).isoformat(), "station": s.name, "rank": rank}])
                db.add(e)
                employees.append(e)
    for rank, code in (("Director", "HQ"), ("Deputy Director (Admin)", "HQ"), ("Deputy Director (Fire Service)", "PND"),
                       ("Deputy Director (Fire Service)", "MRG"), ("Divisional Officer", "PNJ"), ("Assistant Divisional Officer", "PND"),
                       ("Assistant Divisional Officer", "MRG"), ("Assistant Divisional Officer", "PNJ")):
        emp_n += 1
        e = Employee(emp_code=f"GFS{emp_n:04d}", hrms_id=f"HRMS-{100000 + emp_n}", name=name(), rank=rank, station_id=st[code].id,
                     join_date=date(R.randint(1992, 2005), 6, 1), duty_status="on_duty", shift="G", lifecycle="active",
                     hrms_synced_at=datetime.utcnow(), qualifications=["Divisional Officer Course (NFSC)"])
        db.add(e)
        employees.append(e)
    db.flush()

    # training, leave, attendance
    courses = [("Breathing apparatus drill", "drill"), ("High-rise firefighting drill", "drill"), ("Water rescue drill", "drill"),
               ("Hazmat refresher", "course"), ("First aid & CPR", "certification"), ("Rope rescue", "course"),
               ("Monsoon preparedness drill", "drill")]
    tr_rows, att_rows = [], []
    for e in employees:
        for _ in range(R.randint(2, 6)):
            c, k = R.choice(courses)
            d = today - timedelta(days=R.randint(10, 700))
            sc = round(R.uniform(52, 98), 1)
            tr_rows.append(dict(employee_id=e.id, course=c, kind=k, held_on=d, score=sc, passed=sc >= 60,
                                valid_until=(d + timedelta(days=730)) if k == "certification" else None))
        if e.duty_status == "on_duty":
            att_rows.append(dict(employee_id=e.id, day=today, check_in=datetime.combine(today, datetime.min.time()) + timedelta(hours=8, minutes=R.randint(0, 25)), method=R.choice(["web", "mobile"])))
    db.execute(insert(TrainingRecord), tr_rows)
    db.execute(insert(Attendance), att_rows)
    for e in R.sample(employees, 14):
        s0 = today + timedelta(days=R.randint(1, 20))
        db.add(LeaveRequest(employee_id=e.id, leave_type=R.choice(["Earned leave", "Casual leave", "Medical leave", "Commuted leave"]),
                            start=s0, end=s0 + timedelta(days=R.randint(1, 6)), reason="Family function" if R.random() < .5 else "Personal work",
                            status=R.choice(["pending", "pending", "approved"])))

    # ---- users
    def user(u, full, role, station=None, zone=None, emp=None, mfa=False):
        db.add(User(username=u, full_name=full, password_hash=hash_password(DEMO_PASSWORD), role=role,
                    station_id=st[station].id if station else None, zone_id=zones[zone].id if zone else None,
                    employee_id=emp, mfa_enabled=mfa))
    user("admin", "System Administrator", "admin", "HQ")
    user("director", "Director, DFES", "director", "HQ")
    user("do.north", "Divisional Officer, North Zone", "zonal_officer", "PNJ", "NZ")
    user("dd.south", "Deputy Director, South Zone", "zonal_officer", "MRG", "SZ")
    user("sfo.panaji", "Station Fire Officer, Panaji", "station_officer", "PNJ", "NZ")
    user("sfo.margao", "Station Fire Officer, Margao", "station_officer", "MRG", "SZ")
    user("operator.hq", "HQ Control Room Operator", "operator", "HQ", "NZ")
    user("operator.panaji", "Panaji Watch Room Operator", "operator", "PNJ", "NZ")
    user("hr", "HR & Establishment Section", "hr", "HQ")
    user("stores", "Stores & Workshop Officer", "stores", "HQ")
    user("noc.officer", "Designated Officer, Fire Prevention", "noc_officer", "HQ")
    user("analyst", "Planning & Analytics Cell", "analyst", "HQ")
    ff = next(e for e in employees if e.station_id == st["PNJ"].id and e.rank == "Leading Fireman")
    user("crew.panaji", f"{ff.name} (Leading Fireman)", "firefighter", "PNJ", "NZ", emp=ff.id)

    # ---- assets
    assets = []
    vcount = 0
    plan = {"PNJ": 7, "MRG": 7, "MPS": 6, "VSC": 6, "PND": 5, "PRV": 4, "PLR": 4, "VRN": 4, "BCH": 4, "OLG": 3, "KND": 3,
            "VLP": 4, "PRN": 3, "CRC": 3, "CNC": 3, "CNL": 3, "HQ": 4}  # 69 + 4 = 73 appliances (matches DFES fleet in the 2022 response plan)
    for code, n in plan.items():
        cats = (["Water Tender", "Fire Tender", "Emergency Rescue Tender", "Quick Response Vehicle", "Water Bowser", "Fire Motor Cycle"] * 2)[:n]
        if code == "HQ":
            cats = ["Turntable Ladder", "Hydraulic Platform", "Foam Tender", "Emergency Rescue Tender"]
        for c in cats:
            vcount += 1
            mm = dict(VEHICLES)[c]
            yr = R.randint(2009, 2024)
            km = (today.year - yr + 0.5) * R.uniform(5000, 14000)
            a = Asset(code=f"GFS-V{vcount:03d}", name=f"{c} — {st[code].name}", kind="vehicle", category=c, station_id=st[code].id,
                      registration=f"GA-01-G-{R.randint(1000, 9999)}", make_model=mm, year=yr, odometer_km=round(km),
                      engine_hours=round(km / 18), status="available", purchase_cost=R.choice([28, 32, 45, 60, 120, 450]) * 1e5,
                      warranty_until=date(yr + 3, 6, 30))
            db.add(a)
            assets.append(a)
    db.flush()
    for vc, lines in KIT.items():
        for item, q, ess in lines:
            db.add(KitRequirement(vehicle_category=vc, item_category=item, qty=q, essential=ess))
    # SME demo pair (critical 1): Vehicle A and Vehicle B at Panaji, kept free of live incidents
    pnj = [a for a in assets if a.station_id == st["PNJ"].id]
    demo_a, demo_b = pnj[6], pnj[1]  # Water Tender 2 (A) and Fire Tender (B)
    demo_a.name, demo_b.name = "Water Tender 2 — Panaji (demo Vehicle A)", "Fire Tender — Panaji (demo Vehicle B)"
    ecount = 0
    equipment = []

    def item(cat, station_id, loc, parent=None, home=None, status="available", ess=False):
        nonlocal ecount
        ecount += 1
        e = Asset(code=f"GFS-E{ecount:03d}", name=cat, kind="equipment", category=cat, station_id=station_id, location_type=loc,
                  parent_id=parent.id if parent else None, home_vehicle_id=home.id if home else None, status=status, essential=ess,
                  serial=f"{cat.split()[0][:3].upper()}-{R.randint(10000, 99999)}", year=R.randint(2016, 2025),
                  last_service=today - timedelta(days=R.randint(10, 300)), purchase_cost=R.choice([0.4, 0.8, 1.5, 3, 6, 9]) * 1e5)
        db.add(e)
        equipment.append(e)
        return e
    hq_id = st["HQ"].id
    for v in assets:
        for cat, q, ess in KIT.get(v.category, []):
            for k in range(q):
                if v is demo_b and cat == "Thermal imaging camera":
                    continue  # Vehicle B has no thermal camera: shows as a shortage until one is transferred
                if v is demo_b and cat == "Breathing apparatus set" and k == 1:
                    item(cat, hq_id, "workshop", home=v, status="maintenance", ess=ess)  # BA set away for repair
                    continue
                roll = R.random() if v not in (demo_a, demo_b) else 1
                if roll < 0.03:
                    continue  # missing item — appears as a shortage
                if roll < 0.08:
                    item(cat, hq_id, "workshop", home=v, status="maintenance", ess=ess)
                    continue
                item(cat, v.station_id, "vehicle", parent=v, home=v, ess=ess)
    for code in plan:
        for cat in R.sample(EQUIPMENT, R.randint(2, 4)):
            item(cat, st[code].id, "store")
    for code in ("PNJ", "VSC", "MRG", "CNC"):
        item("Inflatable rescue boat", st[code].id, "store")
    item("Breathing apparatus set", st["PNJ"].id, "store", ess=True)  # spare BA set in Panaji store for the demo
    db.flush()
    for e in equipment:
        for k in range(R.randint(1, 3)):
            db.add(MaintenanceRecord(asset_id=e.id, day=today - timedelta(days=60 + 150 * k + R.randint(0, 40)), kind="preventive",
                                     system="test", description=EQUIP_SERVICE.get(e.category, "Periodic check"), cost=R.choice([0, 500, 1500, 4000])))
        if e.location_type == "workshop":
            db.add(WorkOrder(asset_id=e.id, source="inspection", title=f"{e.category} failed periodic test — repair at Central Workshop",
                             notes="Item kept on its own ID; vehicle shows a shortage until it returns."))
    db.flush()

    # maintenance history with a latent hazard (age, usage, overdue service) so the PdM model has signal
    mrows = []
    systems = ["engine", "pump", "brakes", "electrical", "hydraulics", "tyres", "body"]
    for a in assets:
        usage = (a.odometer_km / max(1.0, today.year - a.year + 0.5)) / 9000
        frail = R.uniform(0.5, 1.8) * usage * (1 + max(0, today.year - a.year - 6) * 0.15) * (1.2 if a.category in ("Water Tender", "Water Bowser") else 1)
        weak = R.choice(systems[:5])
        d = max(date(a.year, 3, 1), today - timedelta(days=4 * 365))
        last_service = d
        interval = R.choice([90, 120, 180, 240])
        while d < today:
            d += timedelta(days=7)
            if (d - last_service).days >= interval:
                last_service = d
                mrows.append(dict(asset_id=a.id, day=d, kind="preventive", system="engine",
                                  description="Scheduled service: oil, filters, pump test", cost=R.uniform(8e3, 25e3), downtime_days=1))
            overdue = max(0, (d - last_service).days - 120) / 60
            haz = 0.0045 * frail * (1 + 1.5 * overdue)
            if R.random() < haz:
                sysn = weak if R.random() < 0.55 else R.choice(systems)
                mrows.append(dict(asset_id=a.id, day=d, kind="breakdown", system=sysn,
                                  description=f"{sysn.title()} failure reported by crew", cost=R.uniform(15e3, 1.6e5),
                                  downtime_days=R.randint(1, 12)))
            elif R.random() < haz * 1.4:
                mrows.append(dict(asset_id=a.id, day=d, kind="repair", system=R.choice(systems),
                                  description="Minor repair", cost=R.uniform(3e3, 3e4), downtime_days=R.randint(0, 2)))
        a.last_service = last_service
    db.execute(insert(MaintenanceRecord), mrows)
    for a in R.sample(assets, 5):
        a.status = "maintenance"
        db.add(WorkOrder(asset_id=a.id, title=f"{R.choice(['Pump gland leak', 'Brake overhaul', 'Battery replacement', 'Gearbox noise'])}",
                         status=R.choice(["open", "in_progress"]), source=R.choice(["manual", "inspection", "field"]),
                         opened_at=datetime.utcnow() - timedelta(days=R.randint(1, 9))))
    for a in assets:
        for k in range(2):
            d = today - timedelta(days=R.randint(5, 360))
            res = R.choices(["pass", "advisory", "fail"], [80, 15, 5])[0]
            db.add(Inspection(asset_id=a.id, day=d, inspector=name(), result=res, next_due=d + timedelta(days=180),
                              checklist={"pump_test": res != "fail", "hoses": True, "lights_siren": True, "tyres": res == "pass"},
                              notes=None if res == "pass" else "Pump pressure below rated; re-test after servicing"))
    for i, (item, q, cost, stt) in enumerate([("Breathing apparatus sets (positive pressure)", 20, 18e5, "ordered"),
                                              ("Water tender 4500 L (BS-VI)", 2, 1.1e7, "approved"),
                                              ("Thermal imaging cameras", 6, 9e5, "delivered"),
                                              ("Hydraulic rescue tool kit", 4, 2.4e6, "indent"),
                                              ("Fire hoses 63 mm x 15 m", 200, 1.6e6, "received"),
                                              ("Inflatable rescue boats with OBM", 3, 2.1e6, "approved")]):
        db.add(ProcurementRequest(ref=f"GFS/PROC/{today.year}/{101 + i}", item=item, qty=q, est_cost=cost,
                                  station_id=R.choice(ops).id, status=stt,
                                  history=[{"status": "indent", "on": (today - timedelta(days=60)).isoformat()}]))

    # ---- incidents: 3 years of history driven by weather, season and festivals
    start = today - timedelta(days=3 * 365)
    rows = []
    seq = 0
    for s in ops:
        code = s.code
        rain = {}
        d = start - timedelta(days=90)
        while d <= today:
            rain[d] = climatology(d, s.lat, s.lon)
            d += timedelta(days=1)
        d = start
        while d < today:
            wx = rain[d]
            dry = 0
            k = d - timedelta(days=1)
            while k in rain and dry < 90 and rain[k]["rain_mm"] <= 2.5:
                dry += 1
                k -= timedelta(days=1)
            fire_l = base[code] * 0.62 * math.exp(0.16 * (wx["temp_max_c"] - 31) - 0.025 * (wx["humidity_pct"] - 70)
                                                  + 0.008 * min(dry, 75) - 0.015 * min(wx["rain_mm"], 40)
                                                  + 0.03 * (wx["wind_kmh"] - 14) + 0.6 * festival(d) - 0.35)
            resc_l = base[code] * 0.38 * (1.7 if d.month in (6, 7, 8) else 1.0)
            for is_fire, lam in ((True, fire_l), (False, resc_l)):
                for _ in range(poisson(lam)):
                    seq += 1
                    if is_fire:
                        w = list(FIRE_TYPES_W)
                        if dry > 30:
                            w = [(t, x * (3 if "grass" in t.lower() else 1)) for t, x in w]
                        if code in FOREST and dry > 30:
                            w = [(t, x * (4 if "Forest" in t else 1)) for t, x in w]
                        if code in INDUSTRIAL:
                            w = [(t, x * (4 if "Industrial" in t else 1)) for t, x in w]
                        itype = wchoice(w)
                    else:
                        itype = wchoice(RESCUE_TYPES_W)
                    ts = datetime.combine(d, datetime.min.time()) + timedelta(minutes=int(R.triangular(0, 1440, 900)))
                    rural = code in FOREST
                    disp = ts + timedelta(seconds=R.randint(40, 180))
                    ack = disp + timedelta(seconds=R.randint(15, 90))
                    enr = ack + timedelta(seconds=R.randint(30, 150))
                    arr = enr + timedelta(minutes=max(2, R.gauss(12 if rural else 6, 3.5)))
                    ctrl = arr + timedelta(minutes=max(5, R.gauss(55 if "Industrial" in itype or "Forest" in itype else 25, 12)))
                    clo = ctrl + timedelta(minutes=R.randint(15, 90))
                    sev = R.choices(["low", "medium", "high", "critical"], [35, 45, 16, 4])[0]
                    lvl = {"low": 1, "medium": 1, "high": 2, "critical": 3}[sev]
                    cas = 1 if sev == "critical" and R.random() < 0.25 else 0
                    inj = R.choice([0, 0, 0, 1, 2]) if sev in ("high", "critical") else 0
                    loss = round(R.lognormvariate(11, 1.3)) if is_fire else 0
                    rows.append(dict(number=f"GFS-{d.year}-{seq:06d}", incident_type=itype, severity=sev, level=lvl, status="closed",
                                     location=f"{R.choice(PLACES[code])}, {s.name}", lat=s.lat + R.gauss(0, 0.02), lon=s.lon + R.gauss(0, 0.02),
                                     station_id=s.id, caller_name=name(), caller_phone=f"9{R.randint(100000000, 999999999)}",
                                     received_at=ts, dispatched_at=disp, acknowledged_at=ack, enroute_at=enr, arrived_at=arr, controlled_at=ctrl, closed_at=clo,
                                     cause=R.choice(CAUSES.get(itype, CAUSES["default"])) if is_fire else None,
                                     casualties=cas, injuries=inj, rescues=R.choice([0, 0, 1, 2]) if not is_fire or sev != "low" else 0,
                                     property_loss=loss, property_saved=round(loss * R.uniform(1, 6)) if loss else 0,
                                     report_status="validated", created_by="migrated"))
            d += timedelta(days=1)
    for i in range(0, len(rows), 2000):
        db.execute(insert(Incident), rows[i:i + 2000])
    db.flush()

    # ---- live incidents (today)
    live = [("PNJ", "Commercial fire", "high", 2, "Shop fire near Municipal Market, 18th June Road, Panaji", "on_scene", 3),
            ("MRG", "Residential fire", "medium", 1, "Kitchen fire, 2nd floor flat, Aquem, Margao", "dispatched", 0),
            ("VLP", "Forest fire", "high", 2, "Hill fire spreading near Nagargao, Valpoi", "under_control", 0),
            ("VSC", "Road accident rescue", "medium", 1, "Car overturned, NH-566 near Chicalim", "received", 0)]
    vassets = {c: [a for a in assets if a.station_id == st[c].id and a not in (demo_a, demo_b)] for c in st}
    refs112 = {"PNJ": "ERSS-GA-2611-004127", "MRG": "ERSS-GA-2611-004133", "VLP": None, "VSC": "ERSS-GA-2611-004139"}
    video = (Path(__file__).parent / "sample_media" / "panaji_market_fire_clip.mp4")
    photo = (Path(__file__).parent / "sample_media" / "panaji_market_fire_photo.jpg")
    for code, itype, sev, lvl, loc, status, trapped in live:
        seq += 1
        s = st[code]
        ts = datetime.utcnow() - timedelta(minutes=R.randint(12, 70))
        inc = Incident(number=f"GFS-{today.year}-{seq:06d}", incident_type=itype, severity=sev, level=lvl, status=status,
                       location=loc, lat=s.lat + R.gauss(0, 0.01), lon=s.lon + R.gauss(0, 0.01), station_id=s.id,
                       caller_name=name(), caller_phone=f"9{R.randint(100000000, 999999999)}", persons_trapped=trapped or None,
                       received_at=ts, description=loc, created_by="operator.hq", ref_112=refs112.get(code), call_language="en",
                       dispatched_at=ts + timedelta(minutes=2) if status != "received" else None,
                       acknowledged_at=ts + timedelta(minutes=2, seconds=40) if status != "received" else None,
                       enroute_at=ts + timedelta(minutes=3, seconds=50) if status != "received" else None,
                       arrived_at=ts + timedelta(minutes=10) if status in ("on_scene", "under_control") else None,
                       controlled_at=ts + timedelta(minutes=40) if status == "under_control" else None)
        db.add(inc)
        db.flush()
        db.add(IncidentEvent(incident_id=inc.id, ts=ts, kind="status", text="Call received at Watch Room", by_user="operator.hq"))
        if status != "received":
            for a in vassets[code][:lvl]:
                a.status = "in_use"
                d0 = ts + timedelta(minutes=2)
                onsc = status in ("on_scene", "under_control")
                ups = [{"status": "sent", "ts": d0.isoformat(), "by": "operator.hq", "channel": "system"},
                       {"status": "acknowledged", "ts": (d0 + timedelta(seconds=40)).isoformat(), "by": f"Watch room {s.name}", "channel": "app"},
                       {"status": "en_route", "ts": (d0 + timedelta(minutes=1, seconds=50)).isoformat(), "by": "crew", "channel": "app"}]
                if onsc:
                    ups.append({"status": "on_scene", "ts": (ts + timedelta(minutes=10)).isoformat(), "by": "crew", "channel": "radio"})
                db.add(Deployment(incident_id=inc.id, asset_id=a.id, crew=["Leading Fireman", "Driver Operator", "Fireman x3"],
                                  dispatched_at=d0, acknowledged_at=d0 + timedelta(seconds=40), enroute_at=d0 + timedelta(minutes=1, seconds=50),
                                  onscene_at=ts + timedelta(minutes=10) if onsc else None, updates=ups))
                db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=2), kind="dispatch", text=f"{a.code} {a.category} dispatched", by_user="sfo"))
            db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=3), kind="comm", channel="VHF",
                                 text=f"Zonal Control Room informed; Level {lvl} broadcast to HQ", by_user="system"))
        if status in ("on_scene", "under_control"):
            db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=10), kind="status", text="Crew on scene; size-up in progress", by_user="crew"))
        if code == "PNJ" and video.exists():
            for f, kind, cap, mime in ((video, "video", "Crew helmet-camera clip on arrival (sample footage)", "video/mp4"),
                                       (photo, "photo", "Shop front at Municipal Market (sample photo)", "image/jpeg")):
                if f.exists():
                    data = f.read_bytes()
                    db.add(Media(incident_id=inc.id, kind=kind, filename=f.name, mime=mime, size=len(data), checksum=sha(data), content=data,
                                 caption=cap, captured_at=ts + timedelta(minutes=12), uploaded_by="crew.panaji"))
            db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=13), kind="media", text="Video and photo uploaded from the field app", by_user="crew.panaji"))
        if code == "PNJ":
            db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=18), kind="escalation",
                                 text="Escalated to Level II — second appliance requested from Porvorim", by_user="sfo.panaji"))
        if status == "under_control":
            db.add(IncidentEvent(incident_id=inc.id, ts=ts + timedelta(minutes=40), kind="status", text="Fire under control; cooling operations", by_user="crew"))
        db.add(Notification(title=f"{itype} — {s.name}", body=loc, level="critical" if sev == "high" else "warning",
                            module="M5", station_id=s.id, link=f"/incidents/{inc.id}"))
        if code == "VSC":
            db.add(CallRecord(caller_phone=inc.caller_phone, station_id=s.id, incident_id=inc.id, ai_status="done", language="en",
                              transcript="Hello fire brigade? There is an accident on the highway near Chicalim, a car has turned over, one man is stuck inside, please come fast, it is near the petrol pump.",
                              extracted={"incident_type": "Road accident rescue", "severity": "high", "location": "NH-566 near Chicalim petrol pump",
                                         "persons_trapped": 1, "summary": "Overturned car with one occupant trapped near Chicalim petrol pump.",
                                         "missing_details": ["Exact direction of travel", "Any fuel leak"], "confidence": 0.86, "engine": "seed sample"}))

    # ---- NOC applications from Goa Online (simulated connector)
    for i, sp in enumerate(NOC_SPECS):
        from .ai.rules_goa import CATEGORY_TO_OCCUPANCY
        app = NocApplication(portal_ref=f"GOAONLINE/DFES/NOC/{today.year}/{4100 + i}", noc_type="initial",
                             applicant=f"{name()} for {sp['name']}", establishment_category=sp["cat"],
                             occupancy_class=CATEGORY_TO_OCCUPANCY[sp["cat"]], building_name=sp["name"],
                             address=f"Survey No. {sp['survey']}, {sp['village']}, Goa", station_id=st[sp["station"]].id,
                             lat=st[sp["station"]].lat + R.gauss(0, .01), lon=st[sp["station"]].lon + R.gauss(0, .01),
                             height_m=sp["height"], floors=sp["floors"], basements=sp["basements"], plot_area_sqm=sp["plot"],
                             built_up_sqm=round(sp["plot"] * 0.4 * sp["floors"]), status="received",
                             received_at=datetime.utcnow() - timedelta(days=R.randint(0, 6)),
                             due_by=today + timedelta(days=R.randint(4, 12)), source="goa_online")
        db.add(app)
        db.flush()
        app.original_values = {"establishment_category": app.establishment_category, "height_m": app.height_m, "floors": app.floors,
                               "basements": app.basements, "mixed_uses": [], "source": "Goa Online (as submitted)"}
        pdf = make_plan_pdf(sp)
        db.add(PlanFile(application_id=app.id, version=1, filename=f"{sp['name'].replace(' ', '_')}_plans_v1.pdf", mime="application/pdf",
                        size=len(pdf), pages=len(fitz.open(stream=pdf, filetype="pdf")), checksum=sha(pdf), content=pdf,
                        channel="goa_online", uploaded_by="Goa Online", note="Plan set as submitted on Goa Online"))

    # ---- crew briefing: verified premises and water points (synthetic; owners to be agreed with DFES)
    db.flush()
    for a in db.query(NocApplication).all():
        db.add(Premises(name=a.building_name, address=a.address, keywords=a.building_name.lower(), station_id=a.station_id, lat=a.lat, lon=a.lon,
                        entrance="Main gate on the approach road; fire tender turning space at the rear (per submitted site plan)",
                        access=f"Approach road as per plan; {a.floors} floors, {a.basements or 0} basement(s)",
                        hazards=["Basement parking — smoke logging risk"] if a.basements else ["None recorded"],
                        contact="Building manager (number on Goa Online file)", noc_application_id=a.id,
                        info_owner="Fire Prevention Wing (NOC file)", verified_on=today - timedelta(days=R.randint(5, 60))))
    for nm, adr, kw, code, ent, acc, hz, own in [
        ("Panaji Municipal Market", "18th June Road, Panaji", "municipal market|18th june|panaji market", "PNJ",
         "Gate 2 on 18th June Road (Gate 1 blocked by vendor stalls after 10 am)", "Narrow internal lanes — Water Tender only up to Gate 2; use hose lay inside",
         ["LPG cylinders in food stalls (about 30)", "Overhead electric wiring in lanes", "Heavy crowd 9 am–1 pm"], "Station Fire Officer, Panaji"),
        ("Shanti Nagar Housing Society", "Near Aquem church, Margao", "shanti nagar|aquem", "MRG",
         "Main gate facing Aquem church road; staircase at the left of the lobby", "Lane 4.5 m wide — Fire Tender fits, Water Tender reverses in",
         ["Elderly residents on upper floors", "Piped gas meters at ground floor"], "Station Fire Officer, Margao"),
        ("Chicalim petrol pump stretch, NH-566", "NH-566 near Chicalim", "chicalim|nh-566|petrol pump", "VSC",
         "Service road on the Vasco-bound side", "Divider gap 200 m before the pump", ["Fuel station — no naked flame", "High-speed traffic"], "Station Fire Officer, Vasco")]:
        s0 = st[code]
        db.add(Premises(name=nm, address=adr, keywords=kw, station_id=s0.id, lat=s0.lat + 0.002, lon=s0.lon + 0.002, entrance=ent, access=acc,
                        hazards=hz, contact="Watch room keeps the contact list", info_owner=own, verified_on=today - timedelta(days=R.randint(10, 90))))
    for code, s0 in st.items():
        for k, (kind, cap) in enumerate([("hydrant", "Municipal main, 100 mm"), ("hydrant", "Municipal main, 80 mm"), ("static tank", "2,00,000 L"),
                                         ("well", "Open well, approx. 30,000 L"), ("river/creek", "Draft point, tide dependent")]):
            if kind == "river/creek" and code not in ("PNJ", "VSC", "MRG", "PRV", "CNC", "BCH"):
                continue
            db.add(WaterPoint(name=f"{s0.name} {kind} {k + 1}", kind=kind, station_id=s0.id, lat=s0.lat + R.gauss(0, 0.006), lon=s0.lon + R.gauss(0, 0.006),
                              capacity=cap, status=R.choices(["working", "working", "working", "not working"], [5, 5, 5, 1])[0],
                              verified_on=today - timedelta(days=R.randint(15, 200))))

    # ---- M2 digitisation
    batches = [("Personnel service books — North Zone", "personnel", "HQ Establishment registers", "1986–2025", 1450, 1450, 12, "signed_off"),
               ("Appliance logbooks & workshop registers", "maintenance", "Central Workshop, Panaji", "2008–2025", 2300, 2110, 41, "reconciled"),
               ("Fire incident registers — all stations", "incident", "16 station Watch Rooms", "2015–2025", 9800, 6400, 133, "verifying"),
               ("Fire prevention inspection files", "inspection", "Fire Prevention Wing", "2012–2025", 3100, 900, 18, "scanning"),
               ("Purchase & stores ledgers", "procurement", "Stores Section", "2010–2025", 1200, 0, 0, "planned")]
    for nm, rt, src, yrs, tot, imp, exc, stt in batches:
        db.add(MigrationBatch(name=nm, record_type=rt, source=src, years=yrs, total=tot, imported=imp, exceptions=exc, status=stt,
                              owner="Record custodian, " + src))
    db.flush()
    for i in range(18):
        rt = R.choice(["personnel", "maintenance", "incident", "inspection"])
        stn = R.choice(ops)
        yr = R.randint(2005, 2024)
        dt = f"{yr}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}"
        exception = i == 5  # one intentional, labelled exception for the verification walkthrough
        body = f"Synthetic sample record {i + 1} ({rt})".encode()
        title = f"{rt.title()} register page {R.randint(1, 400)} — {stn.name} — {dt}"
        scan_stn = R.choice([o for o in ops if o.id != stn.id]) if exception else stn
        db.add(Document(title=title + (" — INTENTIONAL EXCEPTION (demo)" if exception else ""), record_type=rt,
                        station_id=stn.id, filename=f"scan_{rt}_{i + 1:03d}.pdf", mime="application/pdf",
                        size=len(body), checksum=sha(body), content=body, year=yr,
                        status="exception" if exception else R.choice(["extracted", "verified", "verified"]), created_by="migration",
                        ocr_text=f"[{rt.upper()} REGISTER] {scan_stn.name} Fire Station · dated {dt} · synthetic OCR text for demo record {i + 1}.",
                        extracted={"record_type": rt, "fields": {"date": dt, "station": scan_stn.name},
                                   **({"exception": f"Station written on the scan ({scan_stn.name}) differs from the register it was filed in ({stn.name}). "
                                                    "Kept on purpose to show how the verifier resolves a mismatch."} if exception else {})}))

    # ---- integrations, backups, signals, warnings
    for code, nm, ref, mod, direction, status, msg in [
        ("HRMS", "Existing Government HRMS", "2.1.1 P01/P03", "M3", "Read master, write approved fields", "simulated", "Simulated connector — awaiting HRMS owner API access"),
        ("GOA_ONLINE", "Goa Online — Fire NOC/Audit portal", "2.1.3 N01", "M8", "Receive applications, return findings", "simulated", "Simulated connector — awaiting Goa Electronics Ltd interface"),
        ("IMD", "IMD / State Meteorological Centre", "2.1.4 R05", "M9", "Ingest observations and forecasts", "pending_access", "IMD access pending; Open-Meteo used as interim provider"),
        ("TELEPHONY", "Control-room telephony / call recorder", "2.1.2 I01", "M5", "Ingest call audio and metadata", "simulated", "Browser upload / recording used until recorder is identified"),
        ("SMS", "Government SMS / email gateway", "2.1.4 R08", "M1", "Send alerts and warnings", "simulated", "Messages logged, not sent, until gateway credentials are provided"),
        ("SDC", "Goa State Data Centre — backup & DR", "2.3 T03", "M1", "Backup, restore, DR", "simulated", "Railway Postgres used for the demo environment")]:
        db.add(Integration(code=code, name=nm, rfp_ref=ref, module=mod, direction=direction, status=status, message=msg,
                           last_sync=datetime.utcnow() - timedelta(minutes=R.randint(3, 300)), records_last_sync=R.randint(0, 500)))
    for k in range(14):
        db.add(BackupJob(ts=datetime.utcnow() - timedelta(days=k), kind="backup", status="success", size_mb=round(R.uniform(800, 1200), 1), tables=34))
    db.add(BackupJob(ts=datetime.utcnow() - timedelta(days=9), kind="restore_test", status="success", size_mb=1044.2, tables=34, note="Restore to isolated instance; row counts reconciled"))
    for txt, area, stc in [("Smoke seen on the hills behind Nagargao, anyone know what's happening?", "Valpoi", "VLP"),
                           ("Huge fire near Panaji market right now!! shops burning", "Panaji", "PNJ"),
                           ("Burning garbage smell near Verna IDC since morning", "Verna", "VRN"),
                           ("Firecrackers left in dry field near Cuncolim, could catch fire", "Cuncolim", "CNL")]:
        db.add(SocialSignal(source="Public social feed (simulated)", text=txt, area_guess=area, station_id=st[stc].id,
                            sentiment=round(R.uniform(-0.8, -0.2), 2), ts=datetime.utcnow() - timedelta(minutes=R.randint(5, 240))))
    db.add(Notification(title="Data migration batch reconciled", body="Appliance logbooks: 2,110 of 2,300 imported; 41 exceptions", module="M2", level="info"))
    db.commit()
    return {"incidents": len(rows), "employees": len(employees), "vehicles": len(assets)}
