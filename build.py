"""Build script for jongexpressproperty.online.

Pulls the listing sheet (or reuses js/data.js with --offline) and generates:
  * js/data.js                    data for the JS-rendered homepage
  * property/*.html + index.html  one static, indexable page per listing
  * area/*.html                   Miri neighbourhood landing pages
  * type/*.html                   property-type landing pages
  * sitemap.xml                   every public URL, with stable lastmod values
  * static listing index + footer links injected into index.html
  * redirect stubs for legacy pages (listings/, PageListing/, semi-detached.html)
"""
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone

os.chdir(os.path.dirname(os.path.abspath(__file__)))

SITE = "https://jongexpressproperty.online"
CSV_URL = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSaVVVJKkYOYo7Gs1vXMme9mBWAEtQUGkFbB7wcL_n-IGGkFzzwvq2yxQgWKuhyZKe-J4tYza3yzLtO/pub?output=csv"
BRAND = "Jong Express Property"
PHONE_INTL = "60169242000"
GA_ID = "G-YNY4XZBS1T"
LOGO = f"{SITE}/photos/icononly.png"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
OFFLINE = "--offline" in sys.argv

# ---------------------------------------------------------------- site content

AREAS = [
    {"slug": "pujut", "name": "Pujut", "re": r"pujut",
     "intro": "Pujut is one of Miri's largest and most established residential townships, numbered by phase from Pujut 1 to Pujut 9 and spreading east of the city centre. It offers a wide mix of terrace, semi-detached, bungalow and detached homes, plus shoplots around the Pujut and Boulevard commercial centres, with schools, eateries and Boulevard Shopping Mall close by. Buyers and tenants choose Pujut for space, convenience and value."},
    {"slug": "senadin", "name": "Senadin", "re": r"senadin",
     "intro": "Senadin lies on the northern side of Miri toward Lutong and blends family neighbourhoods such as Riverview, Curtin Water and Paradise Park with light-industrial and warehouse space. Curtin University Malaysia, the Senadin commercial centre and several supermarkets are nearby, which makes it popular with staff, students, small businesses and families looking for good-value terrace and semi-detached houses."},
    {"slug": "permyjaya", "name": "Permyjaya", "re": r"perm\s?y",
     "intro": "Permyjaya is a fast-growing suburb anchored by Permy Mall and KPJ Miri Specialist Hospital, and it includes the Desa Pujut, Desa Bahagia, Desa Murni and Southlake neighbourhoods. Properties here range from single-storey detached houses on generous land to bungalows and inter shoplots with ample parking, all within a short drive of Boulevard and the city."},
    {"slug": "lutong", "name": "Lutong", "re": r"lutong",
     "intro": "Lutong, north of Miri city, has long been home to oil and gas staff working at the nearby Shell and Petronas offices. It is quieter and more spacious than the town centre, with detached and semi-detached houses, inter shoplots near local supermarkets and malls, and neighbourhoods such as Taman Bayshore. Expect roughly 20 minutes to Miri town."},
    {"slug": "riam", "name": "Riam", "re": r"\briam\b",
     "intro": "Riam is a convenient residential belt close to Miri Airport, Emart Riam shopping mall and Miri General Hospital, covering Taman Tunku, Prosperity Garden, Serene Heights and nearby neighbourhoods. Terrace and semi-detached houses, condos and commercial lots here suit families, airline and hospital staff, and investors who want easy access to the town centre."},
    {"slug": "luak", "name": "Luak", "re": r"luak",
     "intro": "Luak sits on Miri's coastal side, close to the airport, and is known for newer developer-launched housing such as tropical-style single and double storey semi-detached homes. It appeals to buyers who want a modern house at an accessible price while staying within easy reach of schools, shopping and entertainment."},
    {"slug": "lopeng", "name": "Lopeng", "re": r"lopeng",
     "intro": "Lopeng is a well-placed residential and commercial pocket a few minutes from Miri General Hospital, Taman Awam and Miri Times Square. Corner and intermediate terrace houses and three-storey shoplots are common here, making it a practical choice for families, clinics, offices and small businesses."},
    {"slug": "piasau", "name": "Piasau", "re": r"piasau",
     "intro": "Piasau is Miri's main industrial hub and also includes residential neighbourhoods such as Taman Piasau Jaya. Warehouses, semi-detached factories and shoplots are available for sale and for rent, alongside detached and semi-detached houses a short drive from Krokop, Lutong and Boulevard."},
    {"slug": "taman-bayshore", "name": "Taman Bayshore", "re": r"bayshore",
     "intro": "Taman Bayshore is a gated and guarded residential enclave on the Lutong side of Miri, a couple of minutes from the Shell and Petronas offices. Spacious semi-detached homes and Bayshore Villa phases make it a favourite with oil and gas professionals and families who value security and large built-up areas."},
    {"slug": "krokop", "name": "Krokop", "re": r"krokop",
     "intro": "Krokop is an established neighbourhood between Pujut and Piasau, known for its local food spots, Pei Min Middle School and quick access to Boulevard Shopping Mall. Double-storey semi-detached houses, including the Jee Foh area, are the typical offering and are popular with families and tenants."},
    {"slug": "marina", "name": "Marina", "re": r"marina",
     "intro": "Marina, including Marina Phase 2 and Marina ParkCity, is Miri's waterfront city-centre district beside Miri Times Square, hotels and offices. Inter and corner shoplots here suit F&B, office and retail use, and the central location makes them easy to let."},
]
AREA_BY_SLUG = {a["slug"]: a for a in AREAS}

KIND_LABEL = {"house": "House", "project": "New development", "shoplot": "Shoplot", "commercial": "Commercial property",
              "warehouse": "Warehouse", "land": "Land", "condo": "Condo"}

TYPES = [
    {"slug": "houses-for-sale-miri", "name": "Houses for Sale", "h1": "Houses for Sale in Miri",
     "title": "Houses for Sale in Miri, Sarawak | Jong Express Property",
     "desc": "Browse houses and new housing projects for sale in Miri, Sarawak: terrace, semi-detached, bungalow and detached homes in Pujut, Senadin, Lutong and more.",
     "intro": "Looking for a house for sale in Miri? Here are the current terrace, semi-detached, bungalow and detached homes we are marketing, from affordable single-storey terraces to large double-storey bungalows and brand-new developer projects. Every listing shows its price, area and honest pros so you can shortlist before you view.",
     "filter": lambda l: l["status"] == "sale" and l["kind"] in ("house", "project")},
    {"slug": "houses-for-rent-miri", "name": "Houses for Rent", "h1": "Houses for Rent in Miri",
     "title": "Houses for Rent in Miri, Sarawak | Jong Express Property",
     "desc": "Rent a house in Miri, Sarawak. Furnished and unfurnished terrace, semi-detached and corner houses near the airport, hospital and town, with monthly rent shown upfront.",
     "intro": "Searching for a house to rent in Miri? These are the homes currently available for tenancy, with the monthly rental shown upfront. We handle viewings, tenancy agreements and tenant screening so landlords and tenants both get a smooth, transparent process.",
     "filter": lambda l: l["status"] == "rent" and l["kind"] == "house"},
    {"slug": "shoplots-for-sale-miri", "name": "Shoplots for Sale", "h1": "Shoplots for Sale in Miri",
     "title": "Shoplots for Sale in Miri, Sarawak | Commercial Shophouses | Jong Express Property",
     "desc": "Buy shoplots and commercial buildings in Miri, Sarawak: 2, 3 and 4-storey intermediate & corner units in Pujut, Marina, Boulevard, Piasau, Krokop & Lutong.",
     "intro": "Looking to buy a shoplot in Miri for your business or rental yield? Here are all verified commercial shoplots currently for sale across Miri's prime hubs — including Boulevard, Marina, Pujut, Pelita, Piasau, Krokop, Lutong, and Times Square — with upfront asking prices.",
     "filter": lambda l: l["status"] == "sale" and l["kind"] in ("shoplot", "commercial")},
    {"slug": "shoplots-for-rent-miri", "name": "Shoplots for Rent", "h1": "Shoplots for Rent in Miri",
     "title": "Shoplots for Rent in Miri, Sarawak | Ground & Upper Floor Shops | Jong Express Property",
     "desc": "Rent a shoplot or office space in Miri, Sarawak: ground-floor, 1st floor, 2nd floor and whole-unit commercial lots in Marina, Times Square, Senadin, Permyjaya & Riam.",
     "intro": "Searching for a shoplot or office unit to rent in Miri? Compare ground-floor retail lots, upper-floor offices, and whole-unit commercial shoplots across Marina, Miri Times Square, Senadin, Permyjaya, Riam, Krokop, and Town Area with monthly rent shown upfront.",
     "filter": lambda l: l["status"] == "rent" and l["kind"] in ("shoplot", "commercial")},
    {"slug": "shoplots-miri", "name": "All Shoplots", "h1": "Shoplots and Commercial Property in Miri",
     "title": "Shoplots for Sale & Rent in Miri | Jong Express Property",
     "desc": "Shoplots for sale and rent in Miri, Sarawak: inter and corner shoplots in Pujut, Marina, Senadin, Lutong and Riam for F&B, office and retail use.",
     "intro": "From two-storey inter shoplots to three-storey corner units and commercial buildings, these Miri shoplots suit F&B outlets, offices, clinics and retail. Browse all shoplots below, or jump straight to Shoplots for Sale or Shoplots for Rent.",
     "filter": lambda l: l["kind"] in ("shoplot", "commercial")},
    {"slug": "land-for-sale-miri", "name": "Land", "h1": "Land for Sale in Miri",
     "title": "Land for Sale in Miri, Sarawak | Jong Express Property",
     "desc": "Industrial, agricultural and detached land for sale in Miri, Sarawak, including Senadin, Eastwood and Tukau, with size and price shown upfront.",
     "intro": "Whether you are planning a factory, a farm or a future development, these Miri land listings show land size in points and the asking price upfront. Zoning and land title details can be confirmed with us before you commit.",
     "filter": lambda l: l["kind"] == "land"},
    {"slug": "warehouses-miri", "name": "Warehouses", "h1": "Warehouses and Factories in Miri",
     "title": "Warehouses & Factories for Sale or Rent in Miri | Jong Express Property",
     "desc": "Semi-detached warehouses and factories for sale or rent in Miri, Sarawak, in Piasau Industrial, Senadin and Jalan Merbau.",
     "intro": "Miri's industrial belt around Piasau, Senadin and Jalan Merbau offers semi-detached warehouses, detached warehouses and light-industrial factories. These listings suit logistics, workshop and storage needs, with rental or purchase prices shown for each unit.",
     "filter": lambda l: l["kind"] == "warehouse"},
    {"slug": "condos-miri", "name": "Condos", "h1": "Condos and Apartments in Miri",
     "title": "Condos & Apartments in Miri, Sarawak | Jong Express Property",
     "desc": "Condo and apartment units in Miri, Sarawak, including Brighton Condo and Serene Heights in Riam, for sale or rent.",
     "intro": "Condominium living in Miri is a good fit for singles, couples and small families who want low-maintenance space. See the condo units we are currently marketing in Miri, with floor level, view and price details.",
     "filter": lambda l: l["kind"] == "condo"},
    {"slug": "property-for-rent-miri", "name": "Property for Rent", "h1": "Property for Rent in Miri",
     "title": "Property for Rent in Miri, Sarawak | Houses, Shoplots, Warehouses",
     "desc": "All rental properties in Miri, Sarawak: houses, shoplots and warehouses with monthly rent shown upfront. Viewings arranged by Jong Express Property.",
     "intro": "Every listing below is available for rent in Miri, from family houses and condos to shoplots and industrial warehouses. Monthly rent is shown on each card, and we arrange viewings and tenancy paperwork end to end.",
     "filter": lambda l: l["status"] == "rent"},
]

# Local Miri, Sarawak Chinese place names (Krokop = 珠巴, Pujut = 埔奕)
AREA_ZH = {
    "Pujut": "埔奕",
    "Krokop": "珠巴",
    "Senadin": "史纳丁",
    "Permyjaya": "柏迈再也",
    "Lutong": "罗东",
    "Riam": "廉律",
    "Luak": "鲁洼",
    "Lopeng": "罗冰",
    "Piasau": "卑尔骚",
    "Taman Bayshore": "海湾花园",
    "Marina": "滨海城",
    "Times Square": "时代广场",
    "Boulevard": "富丽华",
    "Pelita": "百利达",
    "Taman Tunku": "东姑村",
    "Eastwood": "东林",
    "Airport": "机场区",
    "Town Area": "美里市区",
    "The Wharf": "码头区",
    "Bekenu": "柏哥奴",
    "Bintulu": "民都鲁",
    "Bypass": "美里绕道",
    "Hilltop": "山顶区",
    "Kota Samarahan": "三马拉汉",
    "Kuala Baram": "瓜拉巴兰",
    "Kuala Lumpur": "吉隆坡",
    "Kuching": "古晋",
    "Sungai Dalam": "双溪达南",
    "Taman Awam": "美里公园区",
    "Tanjung": "丹绒区",
    "Tudan": "杜当",
    "Waterfront": "滨海码头区",
}

PROJECT_CAT_LABEL = {
    "landed": "Landed Housing",
    "condo": "Condo & Apartment",
    "commercial": "Commercial & Shoplot",
    "land": "Land Development",
}
PROJECT_CAT_ZH = {
    "landed": "有地住宅",
    "condo": "公寓 / SOHO",
    "commercial": "商业店屋",
    "land": "土地发展",
}
PROJECT_CAT_MS = {
    "landed": "Rumah Bertanah",
    "condo": "Kondo & Pangsapuri",
    "commercial": "Komersial & Shoplot",
    "land": "Tanah",
}
OUTSIDE_MIRI = {"Kuching", "Bintulu", "Kota Samarahan", "Kuala Lumpur", "Bekenu"}


def project_loc_short(area):
    if area == "Kuala Lumpur":
        return "Kuala Lumpur"
    if area in OUTSIDE_MIRI:
        return f"{area}, Sarawak"
    return f"{area}, Miri"


def project_loc_full(area):
    if area == "Kuala Lumpur":
        return "Kuala Lumpur, Malaysia"
    if area in OUTSIDE_MIRI:
        return f"{area}, Sarawak, Malaysia"
    return f"{area}, Miri, Sarawak"


def project_starting_price(p):
    if p.get("min_price"):
        return f"From RM {p['min_price']:,}"
    if p.get("units"):
        return p["units"][0]["price"]
    return "Price on request"


def load_projects():
    raw = read_file("data/projects.json")
    if not raw:
        return []
    return json.loads(raw)

TYPE_HREFLANG = {
    "houses-for-sale-miri": {"zh-Hans-MY": "/zh/fangzi-chushou-miri", "ms-MY": "/ms/rumah-untuk-dijual-miri"},
    "houses-for-rent-miri": {"zh-Hans-MY": "/zh/fangzi-chuzu-miri", "ms-MY": "/ms/rumah-sewa-miri"},
    "shoplots-for-sale-miri": {"zh-Hans-MY": "/zh/dianwu-chushou-miri", "ms-MY": "/ms/kedai-untuk-dijual-sewa-miri"},
    "shoplots-for-rent-miri": {"zh-Hans-MY": "/zh/dianwu-chuzu-miri", "ms-MY": "/ms/kedai-untuk-dijual-sewa-miri"},
    "shoplots-miri": {"zh-Hans-MY": "/zh/dianwu-chushou-miri", "ms-MY": "/ms/kedai-untuk-dijual-sewa-miri"},
    "land-for-sale-miri": {"zh-Hans-MY": "/zh/tudi-chushou-miri", "ms-MY": "/ms/tanah-gudang-miri"},
    "warehouses-miri": {"zh-Hans-MY": "/zh/cangku-gongchang-miri", "ms-MY": "/ms/tanah-gudang-miri"},
    "property-for-rent-miri": {"zh-Hans-MY": "/zh/fangzi-chuzu-miri", "ms-MY": "/ms/rumah-sewa-miri"},
}

ZH_PAGES = [
    {
        "slug": "index", "path": "/zh/", "name": "美里房地产总览",
        "h1": "美里房地产出售与出租 — 屋子、店屋、土地与仓库",
        "title": "美里房地产出售与出租 | 美里房子、店屋、土地 | Jong Express Property",
        "desc": "美里（Miri, Sarawak）真实房源出售与出租：排屋、半独立、独立屋、商业店屋、土地与工业仓库。注册房地产协商员 Jong (REN 84702, Kommons Realty) 透明服务。",
        "intro": "欢迎浏览 Jong Express Property 美里（Miri, Sarawak）中文房产专页。我们坚持 100% 真实房源、绝无虚假广告，涵盖埔奕（Pujut）、史纳丁（Senadin）、柏迈再也（Permyjaya）、罗东（Lutong）、廉律（Riam）、珠巴（Krokop）、卑尔骚（Piasau）及美里滨海城（Marina）等热门区域，协助买家、卖家、业主与租户安心完成交易。",
        "en_path": "/", "ms_path": "/ms/",
        "wa_msg": "你好 Jong，我想了解美里房地产（屋子/店屋/土地）的出售或出租详情。",
        "filter": lambda l: True,
        "faqs": [
            ("在美里买房或买店屋需要注意什么？", "所有房源均由砂拉越美里合法注册房地产协商员 Jong（REN 84702，隶属 Kommons Realty）核实，预约看房前即可了解售价、区域、地契与优缺点。"),
            ("美里哪些地区最热门？", "住宅热门区包括埔奕（Pujut）、史纳丁（Senadin）、柏迈再也（Permyjaya）、廉律（Riam）、罗冰（Lopeng）、罗东（Lutong）及鲁洼（Luak）；商业店屋则集中在滨海城（Marina）、美里时代广场、富丽华（Boulevard）、百利达（Pelita）及珠巴（Krokop）。"),
        ],
    },
    {
        "slug": "dianwu-chushou-miri", "path": "/zh/dianwu-chushou-miri", "name": "美里店屋出售",
        "h1": "美里店屋出售（店屋出售美里）",
        "title": "美里店屋出售 | 店屋出售美里、角头与中间商业店铺 | Jong Express Property",
        "desc": "美里店屋出售（店屋出售美里）：埔奕、滨海城 Marina、富丽华 Boulevard、卑尔骚 Piasau、珠巴 Krokop、百利达与罗东商业店屋出售，明码标价，欢迎预约看店。",
        "intro": "正在寻找美里店屋出售（店屋出售美里）？这里汇总我们目前在美里（Miri, Sarawak）核实可售的两层、三层及四层中间与角头商业店屋，适合餐饮、办公室、诊所、零售或长期收租投资。每间店屋均清楚列出售价与所在商业区。",
        "en_path": "/type/shoplots-for-sale-miri", "ms_path": "/ms/kedai-untuk-dijual-sewa-miri",
        "wa_msg": "你好 Jong，我想了解美里店屋出售的详情，请发更多资料给我。",
        "filter": lambda l: l["status"] == "sale" and l["kind"] in ("shoplot", "commercial"),
        "faqs": [
            ("美里店屋出售价格大约多少？", "美里两层至三层中间店屋售价一般从约 RM 750,000 起，热门商业区（如富丽华 Boulevard、滨海城 Marina、美里时代广场及角头单位）可达 RM 1,400,000 至 RM 3,000,000 以上。"),
            ("如何预约查看美里店屋？", "点击页面上的 WhatsApp 按钮或致电 +60 16-924 2000，告知您感兴趣的店屋名称，Jong（REN 84702）将为您安排实地看店并协助贷款与律师手续。"),
        ],
    },
    {
        "slug": "dianwu-chuzu-miri", "path": "/zh/dianwu-chuzu-miri", "name": "美里店屋出租",
        "h1": "美里店屋出租（店屋出租美里）",
        "title": "美里店屋出租 | 底楼、二楼与商业店铺出租 | Jong Express Property",
        "desc": "美里店屋出租（店屋出租美里）：美里时代广场、滨海城 Marina、柏迈再也、史纳丁、廉律 Emart、珠巴与市区底楼及楼上店屋出租，月租透明。",
        "intro": "寻找美里店屋出租？我们提供美里各大商业区（滨海城 Marina、美里时代广场、柏迈再也、史纳丁、廉律 Emart、珠巴 Krokop、罗东及市区）的底楼旺铺、一楼与二楼办公单位，租金公开透明，全程协助安排看店与租约。",
        "en_path": "/type/shoplots-for-rent-miri", "ms_path": "/ms/kedai-untuk-dijual-sewa-miri",
        "wa_msg": "你好 Jong，我想找美里店屋出租，请问目前有哪些合适单位？",
        "filter": lambda l: l["status"] == "rent" and l["kind"] in ("shoplot", "commercial"),
        "faqs": [
            ("美里店屋月租一般是多少？", "楼上办公单位月租通常从 RM 900 至 RM 2,500 起；底楼商业旺铺视地段与面积而定，一般介于 RM 1,500 至 RM 13,500/月。"),
        ],
    },
    {
        "slug": "fangzi-chushou-miri", "path": "/zh/fangzi-chushou-miri", "name": "美里房子出售",
        "h1": "美里房子出售（房子出售美里）",
        "title": "美里房子出售 | 房子出售美里：排屋、半独立、独立屋与新楼盘 | Jong Express Property",
        "desc": "美里房子出售（美里卖屋）：单层/双层排屋、半独立屋、独立洋房、公寓与发展商新屋，涵盖埔奕 Pujut、史纳丁 Senadin、廉律 Riam、罗东与鲁洼，真实房源透明报价。",
        "intro": "正在找美里房子出售（美里买房）？这里收录美里各区真实可售的单层与双层排屋、半独立屋（Semi-D）、独立屋/洋房、公寓以及全新发展商项目。无虚假房源，清楚标明售价、区域及房型资料。",
        "en_path": "/type/houses-for-sale-miri", "ms_path": "/ms/rumah-untuk-dijual-miri",
        "wa_msg": "你好 Jong，我想了解美里房子出售的资料，可以推荐适合的单位吗？",
        "filter": lambda l: l["status"] == "sale" and l["kind"] in ("house", "project", "condo"),
        "faqs": [
            ("美里买房一般需要多少预算？", "美里单层排屋及部分新发展项目约 RM 338,000 至 RM 500,000 起；双层排屋与半独立屋常见于 RM 550,000 至 RM 1,300,000；大型独立洋房则可达 RM 1,500,000 以上。"),
            ("可以协助申请房屋贷款吗？", "可以。Jong（Kommons Realty, REN 84702）可协助对接本地银行查询贷款资格，并全程跟进律师楼买卖合约（SPA）与交房流程。"),
        ],
    },
    {
        "slug": "fangzi-chuzu-miri", "path": "/zh/fangzi-chuzu-miri", "name": "美里房子出租",
        "h1": "美里房子出租（房子出租美里）",
        "title": "美里房子出租 | 美里租房、排屋半独立与公寓出租 | Jong Express Property",
        "desc": "美里房子出租（美里租房）：史纳丁 Curtin 大学附近、廉律、柏迈再也、卑尔骚、珠巴与东姑村全家具/半家具住宅出租，月租公开，真实可看。",
        "intro": "需要在美里租房？以下为美里目前可入住的排屋、半独立屋、独立屋及公寓出租单位，涵盖史纳丁（靠近科廷大学 Curtin）、柏迈再也、廉律、卑尔骚、珠巴及东姑村等区域，全程协助看房与签署正式租约。",
        "en_path": "/type/houses-for-rent-miri", "ms_path": "/ms/rumah-sewa-miri",
        "wa_msg": "你好 Jong，我想找美里房子出租，请问目前有哪些空房？",
        "filter": lambda l: l["status"] == "rent" and l["kind"] in ("house", "condo"),
        "faqs": [
            ("美里租屋通常月租是多少？", "美里家庭式排屋与半独立屋月租一般介于 RM 1,200 至 RM 3,500/月，视家具配备与地段而定。"),
        ],
    },
    {
        "slug": "tudi-chushou-miri", "path": "/zh/tudi-chushou-miri", "name": "美里土地出售",
        "h1": "美里土地出售（土地出售美里）",
        "title": "美里土地出售 | 住宅地、商业地、工业地与混合区农业地 | Jong Express Property",
        "desc": "美里土地出售：鲁洼、东林 Bypass、史纳丁、罗东、埔奕与都九（Tukau）住宅地、工业地、商业地及混合区农业地出售，透明报价。",
        "intro": "寻找美里土地出售？无论您计划兴建厂房、独立屋住宅、商业项目或农业投资，以下为美里各区（东林 Eastwood、史纳丁、鲁洼/都九、埔奕及罗东）现正出售的各类土地资讯。",
        "en_path": "/type/land-for-sale-miri", "ms_path": "/ms/tanah-gudang-miri",
        "wa_msg": "你好 Jong，我想了解美里土地出售的详情与地契资料。",
        "filter": lambda l: l["kind"] == "land",
        "faqs": [
            ("可以确认土地用途（Mixed Zone / 工业/住宅）吗？", "可以。预约看地前，我们可协助核实土地面积（点数/英亩）、地契类别与基本规划资料。"),
        ],
    },
    {
        "slug": "cangku-gongchang-miri", "path": "/zh/cangku-gongchang-miri", "name": "美里仓库与工厂",
        "h1": "美里仓库与工厂出售及出租",
        "title": "美里仓库与工厂出售出租 | 卑尔骚、史纳丁与东林工业区 | Jong Express Property",
        "desc": "美里工业仓库与半独立厂房出售及出租：卑尔骚工业区 Piasau、史纳丁、杜当 Tudan、东林 Eastwood 与东姑村，适合仓储物流与企业办公。",
        "intro": "寻找美里仓库或工业厂房？我们提供卑尔骚工业区（Piasau Industrial）、史纳丁（Senadin）、杜当工业区（Tudan）、东林（Eastwood）及东姑村的半独立仓库、独立厂房及企业工业单位，支持购买或租赁。",
        "en_path": "/type/warehouses-miri", "ms_path": "/ms/tanah-gudang-miri",
        "wa_msg": "你好 Jong，我想了解美里仓库/工厂出售或出租的详情。",
        "filter": lambda l: l["kind"] == "warehouse",
        "faqs": [
            ("美里工业仓库主要分布在哪些地区？", "主要集中在卑尔骚工业区（Piasau）、史纳丁（Senadin Venture / Desa Senadin）、杜当（Tudan / Permy Technology Park）以及东林（Eastwood）。"),
        ],
    },
]

MS_PAGES = [
    {
        "slug": "index", "path": "/ms/", "name": "Hartanah Miri",
        "h1": "Hartanah Miri Untuk Dijual & Disewa — Rumah, Kedai, Tanah & Gudang",
        "title": "Hartanah Miri Untuk Dijual & Disewa | Rumah & Kedai Miri | Jong Express Property",
        "desc": "Senarai hartanah sah di Miri, Sarawak: rumah untuk dijual, rumah sewa, kedai shoplot, tanah dan gudang di Pujut, Senadin, Permyjaya, Lutong & Riam. Ejen berdaftar REN 84702.",
        "intro": "Selamat datang ke halaman Bahasa Malaysia Jong Express Property. Semua senarai rumah, kedai (shoplot), tanah dan gudang di Miri, Sarawak adalah 100% sah dan telus, diuruskan oleh Perunding Hartanah Berdaftar Jong (REN 84702, Kommons Realty).",
        "en_path": "/", "zh_path": "/zh/",
        "wa_msg": "Hai Jong, saya ingin bertanya tentang hartanah untuk dijual atau disewa di Miri.",
        "filter": lambda l: True,
        "faqs": [
            ("Bagaimana cara membuat temujanji lawatan rumah di Miri?", "Klik butang WhatsApp pada mana-mana senarai atau hubungi +60 16-924 2000. Jong (REN 84702) akan mengatur lawatan mengikut masa yang sesuai untuk anda."),
        ],
    },
    {
        "slug": "rumah-untuk-dijual-miri", "path": "/ms/rumah-untuk-dijual-miri", "name": "Rumah Untuk Dijual",
        "h1": "Rumah Untuk Dijual di Miri, Sarawak",
        "title": "Rumah Untuk Dijual di Miri, Sarawak | Teres, Semi-D & Banglo | Jong Express Property",
        "desc": "Cari rumah untuk dijual di Miri: rumah teres setingkat/dua tingkat, semi-detached, banglo, kondominium dan projek baru di Pujut, Senadin, Permyjaya, Riam, Luak & Lutong.",
        "intro": "Mencari rumah untuk dijual di Miri? Lihat senarai terkini rumah teres, semi-D, banglo, kondominium serta projek perumahan baru di seluruh kawasan utama Miri dengan harga dan maklumat yang jelas.",
        "en_path": "/type/houses-for-sale-miri", "zh_path": "/zh/fangzi-chushou-miri",
        "wa_msg": "Hai Jong, saya berminat dengan rumah untuk dijual di Miri.",
        "filter": lambda l: l["status"] == "sale" and l["kind"] in ("house", "project", "condo"),
        "faqs": [
            ("Berapakah harga rumah untuk dijual di Miri?", "Rumah teres setingkat bermula sekitar RM 338,000 hingga RM 500,000, manakala rumah semi-D dan banglo berbeza mengikut keluasan tanah serta lokasi di Pujut, Senadin, Lutong atau Luak."),
        ],
    },
    {
        "slug": "rumah-sewa-miri", "path": "/ms/rumah-sewa-miri", "name": "Rumah Sewa Miri",
        "h1": "Rumah Sewa di Miri, Sarawak",
        "title": "Rumah Sewa di Miri, Sarawak | Teres, Semi-D & Kondominium | Jong Express Property",
        "desc": "Senarai rumah sewa di Miri, Sarawak: rumah teres, semi-D dan kondo di Senadin, Permyjaya, Riam, Piasau, Krokop dan Taman Tunku. Sewa bulanan dipaparkan dengan jelas.",
        "intro": "Sedang mencari rumah sewa di Miri? Berikut ialah rumah teres, semi-D dan unit kondominium yang tersedia untuk disewa, lengkap dengan kadar sewa bulanan dan perjanjian penyewaan yang teratur.",
        "en_path": "/type/houses-for-rent-miri", "zh_path": "/zh/fangzi-chuzu-miri",
        "wa_msg": "Hai Jong, saya sedang mencari rumah sewa di Miri.",
        "filter": lambda l: l["status"] == "rent" and l["kind"] in ("house", "condo"),
        "faqs": [
            ("Berapakah kadar sewa bulanan rumah di Miri?", "Kadar sewa rumah keluarga di Miri lazimnya bermula dari RM 1,200 hingga RM 3,500 sebulan bergantung kepada kawasan dan kelengkapan perabot."),
        ],
    },
    {
        "slug": "kedai-untuk-dijual-sewa-miri", "path": "/ms/kedai-untuk-dijual-sewa-miri", "name": "Kedai & Shoplot",
        "h1": "Kedai & Shoplot Untuk Dijual dan Disewa di Miri",
        "title": "Kedai & Shoplot Untuk Dijual & Disewa di Miri, Sarawak | Jong Express Property",
        "desc": "Kedai dan shoplot untuk dijual atau disewa di Miri: tingkat bawah, tingkat 1 & 2 serta unit sudut di Marina, Times Square, Boulevard, Pujut, Pelita, Lutong dan Permyjaya.",
        "intro": "Mencari kedai atau shoplot untuk perniagaan atau pelaburan di Miri? Lihat senarai shoplot 2 hingga 4 tingkat untuk dijual dan disewa di kawasan komersial utama seperti Marina, Miri Times Square, Boulevard, Pujut, Pelita dan Permyjaya.",
        "en_path": "/type/shoplots-miri", "zh_path": "/zh/dianwu-chushou-miri",
        "wa_msg": "Hai Jong, saya ingin bertanya tentang kedai / shoplot di Miri.",
        "filter": lambda l: l["kind"] in ("shoplot", "commercial"),
        "faqs": [
            ("Adakah shoplot tersedia untuk dibeli dan disewa?", "Ya, kami mempunyai pilihan kedai tingkat bawah, tingkat atas untuk pejabat serta shoplot penuh untuk dijual dan disewa di seluruh Miri."),
        ],
    },
    {
        "slug": "tanah-gudang-miri", "path": "/ms/tanah-gudang-miri", "name": "Tanah & Gudang",
        "h1": "Tanah & Gudang Industri di Miri, Sarawak",
        "title": "Tanah & Gudang Industri Untuk Dijual & Disewa di Miri | Jong Express Property",
        "desc": "Tanah kediaman, komersial, pertanian, industri serta gudang/kilang semi-D untuk dijual dan disewa di Piasau, Senadin, Eastwood, Tudan dan Luak, Miri.",
        "intro": "Senarai terkini tanah untuk dijual serta gudang dan kilang industri untuk dijual atau disewa di zon perindustrian utama Miri termasuk Piasau, Senadin, Eastwood, Tudan dan Luak.",
        "en_path": "/type/land-for-sale-miri", "zh_path": "/zh/tudi-chushou-miri",
        "wa_msg": "Hai Jong, saya ingin maklumat lanjut tentang tanah atau gudang di Miri.",
        "filter": lambda l: l["kind"] in ("land", "warehouse"),
        "faqs": [],
    },
]

# ---------------------------------------------------------------- text helpers


def escape_html(value=''):
    return str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#039;')


def slugify(value=''):
    s = unicodedata.normalize('NFKC', str(value)).lower().strip().replace('&', 'and')
    s = re.sub(r'[^a-z0-9]+', '-', s)
    s = re.sub(r'^-+|-+$', '', s)
    return s or 'property'


def clean_text(value=''):
    return re.sub(r'\s+', ' ', str(value)).strip()


def strip_symbols(s):
    return ''.join(c for c in s if unicodedata.category(c) not in ('So', 'Sk', 'Cf', 'Mn') and c != '\u203c')


def fix_text(value=''):
    """Normalise fancy unicode and repair the sheet's 'RM' autocorrect damage (PeRM yjaya -> Permyjaya)."""
    s = unicodedata.normalize('NFKC', str(value)).replace('\u3164', ' ')
    return re.sub(r'(?<=[A-Za-z])RM (?=[a-z])', 'rm', s)


def display_title(raw):
    return clean_text(strip_symbols(fix_text(raw)))


def js_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).replace('</', '<\\/')


def format_description_html(raw=''):
    text = fix_text(raw).replace('\r', '')
    lines = [l.strip() for l in text.split('\n')]
    lines = [l for l in lines if l]
    if len(lines) <= 1:
        lines = [p.strip() for p in re.split(r'\s+[•\-–]\s+|\s*•\s*', text) if p.strip()]
    parts, bullets = [], []

    def flush():
        if bullets:
            parts.append('<ul class="desc-list">' + ''.join(f'<li>{b}</li>' for b in bullets) + '</ul>')
            bullets.clear()

    for line in lines:
        m = re.match(r'^[•\-–*·]\s*(.+)$', line)
        if m:
            bullets.append(escape_html(clean_text(m.group(1))))
        elif len(lines) > 1 and re.match(r'^[^\w\s]', line) and line.rstrip().endswith(':'):
            flush()
            parts.append(f'<h3>{escape_html(clean_text(line))}</h3>')
        elif len(lines) > 1 and not bullets and len(line) > 60:
            parts.append(f'<p>{escape_html(clean_text(line))}</p>')
        else:
            bullets.append(escape_html(clean_text(line)))
    flush()
    return ''.join(parts)


def first_match(pattern, text, group=1):
    m = re.search(pattern, text, re.I)
    return m.group(group).strip() if m else None


def extract_facts(text):
    t = clean_text(strip_symbols(fix_text(text)))
    facts = {}
    beds = first_match(r'(\d+)\s*\+?\s*bed\s?rooms?', t)
    baths = first_match(r'(\d+)\s*bath\s?rooms?', t)
    land = first_match(r'land\s*size\s*(?:from)?\s*:?\s*([\d.,]+)\s*(?:points?|pts)', t)
    built = first_match(r'built[\s-]*up\s*(?:area)?\s*(?:from)?\s*:?\s*([\d.,]+)\s*\+?\s*sq', t)
    if beds:
        facts['Bedrooms'] = beds
    if baths:
        facts['Bathrooms'] = baths
    if land:
        facts['Land size'] = f"{land.rstrip('.,')} points"
    if built:
        facts['Built-up area'] = f"{built.rstrip('.,')} sq ft"
    furn = first_match(r'(fully furnished|partially furnished|partly furnished|unfurnished)', t)
    if furn:
        facts['Furnishing'] = furn.title()
    return facts


def parse_price(raw):
    s = str(raw or '').strip()
    m = re.search(r'RM\s*([\d,]+(?:\.\d+)?)(?:\s*(million|mil|k)\b|\s*(m)\b(?!\s*/))?', s, re.I)
    if not m:
        return None, 'Price on request'
    num = float(m.group(1).replace(',', ''))
    suffix = (m.group(2) or m.group(3) or '').lower()
    if suffix in ('m', 'mil', 'million'):
        num *= 1_000_000
    elif suffix == 'k':
        num *= 1_000
    text = f"RM {num:,.0f}" if num == int(num) else f"RM {num:,.2f}"
    return num, text


# ---------------------------------------------------------------- data model


def classify(title, typ):
    t, ty = title.lower(), (typ or '').lower()
    if 'condo' in t or 'apartment' in t:
        return 'condo'
    if 'warehouse' in t or 'factory' in t:
        return 'warehouse'
    if ty == 'land' or re.search(r'\bland\s+at\b', t):
        return 'land'
    if ty == 'project':
        return 'project'
    if 'shoplot' in t or 'commercial building' in t:
        return 'shoplot'
    if 'shop' in ty or 'commercial' in ty:
        return 'commercial'
    return 'house'


def match_areas(title, area_raw):
    for hay in (title, area_raw):
        found = [a["slug"] for a in AREAS if re.search(a["re"], hay, re.I)]
        if found:
            return found
    return []


def resolve_images(raw):
    out = []
    for part in str(raw or '').split(','):
        url = part.strip()
        if not url:
            continue
        name = urllib.parse.unquote(url.rsplit('/', 1)[-1])
        local = next((c for c in (name, name.replace(':', '-')) if os.path.isfile(os.path.join('photos', c))), None)
        if local:
            res = '/photos/' + urllib.parse.quote(local)
        elif url.startswith('http'):
            print(f"  warning: photo not found locally, keeping external URL: {url}")
            res = url
        else:
            continue
        if res not in out:
            out.append(res)
    return out


def build_listings(rows):
    listings, used = [], set()
    for item in rows:
        raw_name = item.get('Property Name') or ''
        if not clean_text(raw_name):
            continue
        slug = slugify(raw_name)
        base, n = slug, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        title = display_title(raw_name)
        typ = clean_text(item.get('Type') or '')
        status_raw = (item.get('Status') or '').lower()
        status = 'sold' if 'sold' in status_raw else 'rent' if 'rent' in status_raw else 'sale'
        kind = classify(title, typ)
        area_raw = clean_text(fix_text(item.get('Area') or ''))
        area_slugs = match_areas(title, area_raw)
        area_label = AREA_BY_SLUG[area_slugs[0]]["name"] if area_slugs else (area_raw.split('/')[0].strip() or 'Miri')
        price_num, price_text = parse_price(item.get('Price'))
        if status == 'rent' and price_num:
            price_text += '/month'
        raw_desc = item.get('The Good (Pros)') or ''
        listings.append({
            "slug": slug, "title": title, "seo_title": title, "status": status, "kind": kind,
            "area_slugs": area_slugs, "area_label": area_label,
            "price_num": price_num, "price_text": price_text, "raw_desc": raw_desc,
            "facts": extract_facts(raw_desc), "images": resolve_images(item.get('Image Name')),
            "video": clean_text(item.get('Video Link') or ''), "url": f"/property/{slug}",
        })

    # Disambiguate duplicate titles for SEO (<title> and <h1>) while preserving existing URL slugs
    by_title = {}
    for l in listings:
        norm = re.sub(r'[,\s]+miri$', '', l["title"].lower()).strip()
        by_title.setdefault(norm, []).append(l)
    for grp in by_title.values():
        if len(grp) < 2:
            continue
        used_seo = set()
        for idx, l in enumerate(grp, 1):
            extra = []
            if l["price_num"]:
                extra.append(l["price_text"])
            if 'Land size' in l["facts"]:
                extra.append(l["facts"]["Land size"])
            elif 'Built-up area' in l["facts"]:
                extra.append(l["facts"]["Built-up area"])
            candidate = f"{l['title']} ({', '.join(extra)})" if extra else f"{l['title']} (Option {idx})"
            if candidate.lower() in used_seo:
                candidate = f"{l['title']} ({l['price_text']}, Option {idx})" if l["price_num"] else f"{l['title']} (Option {idx})"
            used_seo.add(candidate.lower())
            l["seo_title"] = candidate
    return listings


def sale_word(l):
    return l["status"] if l["status"] in ('rent', 'sold') else 'sale'


STATUS_BADGE = {'rent': 'For Rent', 'sold': 'Sold', 'sale': 'For Sale'}


def meta_description(l):
    limit = 155
    if l['status'] == 'sold':
        base = f"{KIND_LABEL[l['kind']]} sold in {l['area_label']}, Miri, Sarawak, previously listed at {l['price_text']}."
    else:
        base = f"{KIND_LABEL[l['kind']]} for {sale_word(l)} in {l['area_label']}, Miri, Sarawak at {l['price_text']}."
    f = l["facts"]
    bits = []
    if 'Bedrooms' in f:
        bits.append(f"{f['Bedrooms']} bedrooms")
    if 'Bathrooms' in f:
        bits.append(f"{f['Bathrooms']} bathrooms")
    if 'Land size' in f:
        bits.append(f"land {f['Land size']}")
    if 'Built-up area' in f:
        bits.append(f"built-up {f['Built-up area']}")
    chosen = []
    for bit in bits:
        if len(f"{base} {', '.join(chosen + [bit])}.") <= limit:
            chosen.append(bit)
    desc = f"{base} {', '.join(chosen)}." if chosen else base
    tail = " WhatsApp us to view."
    if len(desc + tail) <= limit:
        desc += tail
    if len(desc) > limit + 5:
        desc = desc[:limit + 5].rsplit(' ', 1)[0].rstrip(',;:-') + '.'
    return desc


# ---------------------------------------------------------------- html chrome

NAV_LINKS = [("/", "Home"), ("/property/", "All Listings"), ("/projects/", "New Projects"),
             ("/type/houses-for-sale-miri", "Houses"), ("/type/shoplots-miri", "Shoplots"),
             ("/type/property-for-rent-miri", "For Rent"), ("/faq", "FAQ")]


def gtag_snippet():
    return f"""<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', '{GA_ID}');
  </script>"""


def site_header(lang='en'):
    if lang == 'zh':
        nav_items = [("/zh/", "中文首页"), ("/zh/xin-loupan-miri", "新楼盘"), ("/zh/fangzi-chushou-miri", "房子出售"),
                     ("/zh/dianwu-chushou-miri", "店屋出售"), ("/zh/fangzi-chuzu-miri", "房子出租"),
                     ("/zh/dianwu-chuzu-miri", "店屋出租"), ("/", "English")]
        contact_link = '<a href="/#contact">联系<span class="notranslate">&nbsp;Jong</span></a>'
        toggle_label = "切换导航菜单"
    elif lang == 'ms':
        nav_items = [("/ms/", "Utama BM"), ("/ms/projek-baru-miri", "Projek Baru"), ("/ms/rumah-untuk-dijual-miri", "Rumah Jual"),
                     ("/ms/rumah-sewa-miri", "Rumah Sewa"), ("/ms/kedai-untuk-dijual-sewa-miri", "Kedai"), ("/", "English")]
        contact_link = '<a href="/#contact">Hubungi<span class="notranslate">&nbsp;Jong</span></a>'
        toggle_label = "Tukar menu navigasi"
    else:
        nav_items = NAV_LINKS
        contact_link = '<a href="/#contact">Contact<span class="notranslate">&nbsp;Jong</span></a>'
        toggle_label = "Toggle navigation menu"
    links = ''.join(f'<a href="{h}">{escape_html(n)}</a>' for h, n in nav_items) + contact_link
    toggle = (f'<button type="button" class="menu-toggle" aria-label="{toggle_label}" aria-expanded="false">'
              '<span class="bar"></span><span class="bar"></span><span class="bar"></span></button>')
    return f'<header><a href="{"/" if lang == "en" else f"/{lang}/"}" class="logo"><span class="notranslate">{BRAND}</span></a>{toggle}<nav>{links}<div id="lang-switch"></div></nav></header>'


def footer_links_html(indexable_areas, indexable_types):
    areas = ''.join(f'<li><a href="/area/{a["slug"]}">Property in {escape_html(a["name"])}</a></li>' for a in indexable_areas)
    types = ''.join(f'<li><a href="/type/{t["slug"]}">{escape_html(t["name"])} in Miri</a></li>' for t in indexable_types)
    return (f'<div class="footer-cols"><div><h4>Miri Areas</h4><ul>{areas}</ul></div>'
            f'<div><h4>Property Types</h4><ul><li><a href="/projects/">New Developer Projects</a></li>{types}</ul></div>'
            f'<div><h4>中文 / Bahasa Malaysia</h4><ul>'
            f'<li><a href="/zh/">美里房地产总览 (中文)</a></li>'
            f'<li><a href="/zh/xin-loupan-miri">美里新楼盘出售</a></li>'
            f'<li><a href="/zh/dianwu-chushou-miri">美里店屋出售</a></li>'
            f'<li><a href="/zh/dianwu-chuzu-miri">美里店屋出租</a></li>'
            f'<li><a href="/zh/fangzi-chushou-miri">美里房子出售</a></li>'
            f'<li><a href="/zh/fangzi-chuzu-miri">美里房子出租</a></li>'
            f'<li><a href="/zh/tudi-chushou-miri">美里土地出售</a></li>'
            f'<li><a href="/zh/cangku-gongchang-miri">美里仓库与工厂</a></li>'
            f'<li><a href="/ms/">Hartanah Miri (BM)</a></li>'
            f'<li><a href="/ms/projek-baru-miri">Projek Baru Miri</a></li>'
            f'<li><a href="/ms/rumah-untuk-dijual-miri">Rumah Untuk Dijual Miri</a></li>'
            f'<li><a href="/ms/kedai-untuk-dijual-sewa-miri">Kedai &amp; Shoplot Miri</a></li></ul></div>'
            f'<div><h4>{BRAND}</h4><ul><li><a href="/property/">All Miri listings</a></li>'
            f'<li><a href="/projects/">New Developer Projects</a></li>'
            f'<li><a href="/miri-property-price-guide">Miri Property Price Guide</a></li>'
            f'<li><a href="/faq">FAQ</a></li>'
            f'<li><a href="/privacy">Privacy Policy &amp; Terms</a></li>'
            f'<li><a href="https://wa.me/{PHONE_INTL}" rel="noopener">WhatsApp +60 16-924 2000</a></li>'
            f'<li><button type="button" class="wechat-link" data-wechat-open aria-haspopup="dialog">WeChat {WECHAT_ID}</button></li></ul></div></div>')


WECHAT_ID = "ivanjong0809"
WECHAT_WIDGET = (
    '<div id="wechat-modal" hidden><div class="wechat-dialog" role="dialog" aria-modal="true" aria-labelledby="wechat-title">'
    '<button type="button" class="wechat-close" data-wechat-close aria-label="Close WeChat dialog">&times;</button>'
    '<h2 id="wechat-title">Contact on WeChat</h2>'
    f'<p class="wechat-id">WeChat ID: <strong>{WECHAT_ID}</strong></p>'
    '<div class="wechat-actions"><button type="button" data-wechat-copy aria-label="Copy WeChat ID ' + WECHAT_ID + '">Copy WeChat ID</button>'
    '<button type="button" data-wechat-qr aria-expanded="false" aria-controls="wechat-qr-panel">Scan QR</button></div>'
    '<p class="wechat-status" role="status" aria-live="polite"></p>'
    '<div class="wechat-qr-panel" id="wechat-qr-panel" hidden><img src="/photos/wechat-qr.png" width="600" height="804" decoding="async" alt="WeChat QR code for Jong (ivanjong0809)" />'
    '<p>Open WeChat &gt; Scan</p></div></div></div>\n'
    '  <script src="/js/wechat.js" defer></script>')


def contact_fab(wa_href, lang='en'):
    btn_label = "\U0001F4AC 联系我们" if lang == 'zh' else ("\U0001F4AC Hubungi Kami" if lang == 'ms' else "\U0001F4AC Contact Us")
    wc_label = "微信 WeChat" if lang == 'zh' else "WeChat"
    return (f'<div class="contact-fab" id="contact-fab"><button type="button" class="contact-fab-btn" aria-haspopup="true" aria-expanded="false" aria-controls="contact-fab-menu">{btn_label}</button>'
            '<div class="contact-fab-menu" id="contact-fab-menu" role="menu" hidden>'
            f'<a role="menuitem" class="contact-fab-wa" href="{wa_href}" target="_blank" rel="noopener noreferrer">WhatsApp</a>'
            f'<button type="button" role="menuitem" data-wechat-open aria-haspopup="dialog">{wc_label}</button></div></div>')


def site_footer(ctx, lang='en'):
    if lang == 'zh':
        copy_line = f'&copy; {BRAND}. 砂拉越美里注册房地产协商员 Jong (REN 84702), Kommons Realty.'
        wa_href = f"https://wa.me/{PHONE_INTL}?text=" + urllib.parse.quote("你好 Jong，我想了解美里房源详情。")
    elif lang == 'ms':
        copy_line = f'&copy; {BRAND}. Perunding Hartanah Berdaftar Jong (REN 84702), Kommons Realty, Miri, Sarawak.'
        wa_href = f"https://wa.me/{PHONE_INTL}?text=" + urllib.parse.quote("Hai Jong, saya berminat dengan senarai hartanah di Miri.")
    else:
        copy_line = f'&copy; {BRAND}. Represented by Jong (REN 84702), Kommons Realty, Miri, Sarawak.'
        wa_href = "https://wa.me/" + PHONE_INTL + "?text=Hi%20Jong,%20I%20am%20interested%20in%20your%20listings"
    return (f'<footer class="site-footer">{ctx["footer_links"]}'
            f'<p>{copy_line}</p></footer>\n'
            f'  {contact_fab(wa_href, lang=lang)}\n'
            f'  {WECHAT_WIDGET}')


def page_shell(ctx, *, title, desc, path, og_image, body, jsonld=(), robots=None, lightbox=False, lang='en-MY', og_locale='en_MY', header_lang='en', alternates=None):
    url = SITE + path
    ld = ''.join(f'\n  <script type="application/ld+json">\n{js_json(o)}\n  </script>' for o in jsonld)
    robots_tag = f'\n  <meta name="robots" content="{robots}" />' if robots else ''
    lightbox_script = '\n   <script src="/js/pdp-lightbox.js" defer></script>' if lightbox else ''
    alt_map = dict(alternates or {})
    if lang not in alt_map:
        alt_map[lang] = path
    alt_tags = '\n  '.join(f'<link rel="alternate" hreflang="{escape_html(code)}" href="{escape_html(SITE + p)}" />' for code, p in alt_map.items())
    return f"""<!DOCTYPE html>
<html lang="{escape_html(lang)}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape_html(title)}</title>
  <meta name="description" content="{escape_html(desc)}" />{robots_tag}
  <link rel="canonical" href="{escape_html(url)}" />
  {alt_tags}
  <link rel="icon" type="image/png" href="/photos/icononly.png" />
  <meta property="og:title" content="{escape_html(title)}" />
  <meta property="og:description" content="{escape_html(desc)}" />
  <meta property="og:image" content="{escape_html(og_image)}" />
  <meta property="og:url" content="{escape_html(url)}" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="{BRAND}" />
  <meta property="og:locale" content="{escape_html(og_locale)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{escape_html(title)}" />
  <meta name="twitter:description" content="{escape_html(desc)}" />
  <meta name="twitter:image" content="{escape_html(og_image)}" />
  <link rel="stylesheet" href="/css/style.css" />
  <link rel="stylesheet" href="/css/seo.css" />
  <link rel="stylesheet" href="/css/wechat.css" />
  {gtag_snippet()}{ld}
</head>
<body>
  {site_header(header_lang)}
{body}
  {site_footer(ctx, header_lang)}
  <script src="/js/lang-switch.js" defer></script>{lightbox_script}
</body>
</html>
"""


def breadcrumb_html(trail):
    parts = [escape_html(n) if i == len(trail) - 1 else f'<a href="{h}">{escape_html(n)}</a>' for i, (n, h) in enumerate(trail)]
    return '<nav class="breadcrumb" aria-label="Breadcrumb">' + '<span class="sep">›</span>'.join(parts) + '</nav>'


def breadcrumb_ld(trail):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + h} for i, (n, h) in enumerate(trail)]}


def clean_ld(o):
    if isinstance(o, dict):
        return {k: clean_ld(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [clean_ld(v) for v in o]
    return o


def abs_url(path):
    return path if path.startswith('http') else SITE + path


def card_html(l):
    img = l["images"][0] if l["images"] else '/photos/icononly.png'
    badge = STATUS_BADGE[l["status"]]
    return (f'<article class="card"><a href="{l["url"]}"><img src="{escape_html(img)}" alt="{escape_html(l["title"])} - {badge.lower()} in {escape_html(l["area_label"])}, Miri" loading="lazy" decoding="async" />'
            f'<div class="card-body"><div class="card-price">{escape_html(l["price_text"])}</div>'
            f'<div class="card-title">{escape_html(l["title"])}</div>'
            f'<div class="card-area">{badge} · {escape_html(l["area_label"])}, Miri</div></div></a></article>')


# ---------------------------------------------------------------- page builders


def related_listings(l, listings, limit=6):
    def score(o):
        s = 0
        if set(o["area_slugs"]) & set(l["area_slugs"]):
            s += 4
        if o["kind"] == l["kind"]:
            s += 3
        if o["status"] == l["status"]:
            s += 2
        return -s, o["slug"]
    return sorted([o for o in listings if o["slug"] != l["slug"] and o["status"] != 'sold'], key=score)[:limit]


def build_property_page(ctx, l, listings):
    title = l["seo_title"]
    full_title = f"{title}{'' if 'miri' in title.lower() else ', Miri'} for {sale_word(l).title()} | {BRAND}"
    desc = meta_description(l)
    images = l["images"] or ['/photos/icononly.png']
    badge = STATUS_BADGE[l["status"]]
    kind = KIND_LABEL[l["kind"]]
    page_url = f"{SITE}{l['url']}"

    wa_msg = f"Hi Jong, I'm interested in this property:\n\n{title}\n{l['price_text']}\n{l['area_label']}, Miri\n{page_url}\n\nPlease tell me more details!"
    wa_link = f"https://wa.me/{PHONE_INTL}?text={urllib.parse.quote(wa_msg)}"

    alt_status = 'sold' if l['status'] == 'sold' else 'for ' + sale_word(l)
    gallery = ''.join(
        f'<img src="{escape_html(src)}" alt="{escape_html(title)} - {kind.lower()} {alt_status} in {escape_html(l["area_label"])}, Miri (photo {i + 1} of {len(images)})" '
        f'loading="{"eager" if i == 0 else "lazy"}" decoding="async" />' for i, src in enumerate(images))

    facts = {"Price": l["price_text"], "Status": badge, "Property type": kind, "Location": f"{l['area_label']}, Miri, Sarawak"}
    facts.update(l["facts"])
    facts_html = ''.join(f'<div><strong>{escape_html(k)}</strong>{escape_html(v)}</div>' for k, v in facts.items())

    f = l["facts"]
    bits = []
    if 'Bedrooms' in f:
        bits.append(f"{f['Bedrooms']} bedrooms")
    if 'Bathrooms' in f:
        bits.append(f"{f['Bathrooms']} bathrooms")
    if 'Land size' in f:
        bits.append(f"a land size of {f['Land size']}")
    if 'Built-up area' in f:
        bits.append(f"a built-up area of {f['Built-up area']}")
    fact_sentence = ''
    if bits:
        fact_sentence = " It offers " + (', '.join(bits[:-1]) + ' and ' if len(bits) > 1 else '') + bits[-1] + '.'
    if l['status'] == 'sold':
        availability = f"has been sold. It was located in {l['area_label']}, Miri, Sarawak, and listed at {l['price_text']}."
        cta = "to ask about similar properties"
    else:
        availability = f"is available for {sale_word(l)} in {l['area_label']}, Miri, Sarawak, listed at {l['price_text']}."
        cta = "to arrange a viewing"
    intro = (f"This {kind.lower()} {availability}"
             f"{fact_sentence} Contact Jong (REN 84702, Kommons Realty) {cta}.")

    desc_html = '' if clean_text(l["raw_desc"]) in ('', '-') else format_description_html(l["raw_desc"])
    video_html = f'<p><a href="{escape_html(l["video"])}" target="_blank" rel="noopener">▶ Watch the video tour</a></p>' if l["video"] else ''

    trail = [("Home", "/")]
    type_slugs = ctx["type_for_kind"].get((l["kind"], l["status"]), [])
    type_page = next((t for t in ctx["types"] if t["slug"] in type_slugs), None)
    trail.append((type_page["name"] + " in Miri", f"/type/{type_page['slug']}") if type_page else ("All Listings", "/property/"))
    trail.append((title, l["url"]))

    related = related_listings(l, listings)
    related_html = f'<h2>Related listings in Miri</h2><div class="card-grid">{"".join(card_html(r) for r in related)}</div>' if related else ''
    area_links = ''.join(f'<a href="/area/{s}">More property in {escape_html(AREA_BY_SLUG[s]["name"])}</a>' for s in l["area_slugs"] if s in ctx["area_ok"])

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <p><span class="badge{' ' + l['status'] if l['status'] in ('rent', 'sold') else ''}">{badge}</span> {escape_html(kind)} · {escape_html(l['area_label'])}, Miri</p>
    <h1>{escape_html(title)}</h1>
    <p class="price-line">{escape_html(l['price_text'])}</p>
    <div class="{'gallery single' if len(images) == 1 else 'gallery'}">{gallery}</div>
    <p>{escape_html(intro)}</p>
    <div class="facts">{facts_html}</div>
    <h2>Property details</h2>
    <div class="description">{desc_html}</div>
    {video_html}
    <div class="cta-row">
      <a class="wa-btn" href="{wa_link}" target="_blank" rel="noopener">💬 Chat on WhatsApp (+60 16-924 2000)</a>
      <a class="back-btn" href="/property/">Browse all Miri listings</a>
    </div>
    <div class="chip-row">{area_links}</div>
    {related_html}
  </main>"""

    offer = None
    if l["price_num"]:
        offer = {"@type": "Offer", "url": page_url, "price": f"{l['price_num']:.2f}", "priceCurrency": "MYR",
                 "availability": "https://schema.org/SoldOut" if l["status"] == 'sold' else "https://schema.org/InStock",
                 "seller": {"@type": "RealEstateAgent", "name": BRAND, "url": SITE + "/", "telephone": "+" + PHONE_INTL}}
        if l["status"] == 'rent':
            offer["priceSpecification"] = {"@type": "UnitPriceSpecification", "price": f"{l['price_num']:.2f}", "priceCurrency": "MYR", "unitCode": "MON", "unitText": "month"}
    address = {"@type": "PostalAddress", "streetAddress": l["area_label"], "addressLocality": "Miri", "addressRegion": "Sarawak", "addressCountry": "MY"}
    img_abs = [abs_url(i) for i in images]
    listing_ld = {"@context": "https://schema.org", "@type": "RealEstateListing", "name": title, "url": page_url,
                  "description": desc, "image": img_abs, "inLanguage": "en-MY",
                  "contentLocation": {"@type": "Place", "name": f"{l['area_label']}, Miri", "address": address},
                  "offers": offer}
    product_ld = {"@context": "https://schema.org", "@type": "Product", "name": title, "description": desc, "image": img_abs,
                  "sku": l["slug"], "category": kind if l["status"] == 'sold' else f"{kind} for {sale_word(l)}", "url": page_url,
                  "brand": {"@type": "Brand", "name": BRAND}, "offers": offer}
    ld = [clean_ld(listing_ld), clean_ld(product_ld), clean_ld(breadcrumb_ld(trail))]
    return page_shell(ctx, title=full_title, desc=desc, path=l["url"], og_image=abs_url(images[0]), body=body, jsonld=ld, lightbox=True)


def price_range_sentence(group):
    sales = [l["price_num"] for l in group if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
    rents = [l["price_num"] for l in group if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
    bits = []
    if sales:
        lo, hi = min(sales), max(sales)
        bits.append(f"asking prices for sale run from RM {lo:,.0f}" + (f" to RM {hi:,.0f}" if hi != lo else ''))
    if rents:
        lo, hi = min(rents), max(rents)
        bits.append(f"monthly rents run from RM {lo:,.0f}" + (f" to RM {hi:,.0f}" if hi != lo else ''))
    if not bits:
        return ''
    text = ' and '.join(bits)
    return text[0].upper() + text[1:] + '.'


def collection_ld(name, desc, path, group, trail):
    return [clean_ld({"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "description": desc, "url": SITE + path,
                      "inLanguage": "en-MY", "about": {"@type": "Place", "name": "Miri, Sarawak, Malaysia"}}),
            {"@context": "https://schema.org", "@type": "ItemList", "numberOfItems": len(group),
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": SITE + l["url"], "name": l["title"]} for i, l in enumerate(group)]},
            breadcrumb_ld(trail)]


def other_links_chips(ctx, exclude_area=None, exclude_type=None):
    a = ''.join(f'<a href="/area/{x["slug"]}">{escape_html(x["name"])}</a>' for x in ctx["areas"] if x["slug"] != exclude_area)
    t = ''.join(f'<a href="/type/{x["slug"]}">{escape_html(x["name"])}</a>' for x in ctx["types"] if x["slug"] != exclude_type)
    return a, t


def median_val(nums):
    if not nums:
        return None
    s = sorted(nums)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def area_faqs(name, group, mix):
    sales = [l["price_num"] for l in group if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
    rents = [l["price_num"] for l in group if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
    price_bits = []
    if sales:
        med = median_val(sales)
        price_bits.append(f"Properties for sale in {name}, Miri currently range from RM {min(sales):,.0f} to RM {max(sales):,.0f} (median around RM {med:,.0f}).")
    if rents:
        med_r = median_val(rents)
        price_bits.append(f"Monthly rentals in {name} currently range from RM {min(rents):,.0f} to RM {max(rents):,.0f} per month (typical rent around RM {med_r:,.0f}/month).")
    price_ans = " ".join(price_bits) if price_bits else f"Prices in {name}, Miri vary by property type and size. WhatsApp Jong at +60 16-924 2000 for current market rates."
    types_ans = (f"Jong Express Property currently markets {len(group)} verified propert{'y' if len(group) == 1 else 'ies'} in {name}, Miri ({mix}). Every listing is verified available with transparent details."
                 if group else f"Availability in {name}, Miri changes regularly across houses, shoplots and commercial units. Contact Jong to be notified of new listings.")
    view_ans = f"Tap the WhatsApp button on any {name} listing or message Jong Kiat Shan (REN 84702, Kommons Realty) at +60 16-924 2000 or WeChat ivanjong0809 to arrange a physical viewing."
    return [
        (f"How much does property cost in {name}, Miri?", price_ans),
        (f"What types of properties are available in {name}, Miri?", types_ans),
        (f"How do I arrange a property viewing in {name}, Miri?", view_ans),
    ]


def build_area_page(ctx, area, group):
    name = area["name"]
    path = f"/area/{area['slug']}"
    title = f"Property for Sale & Rent in {name}, Miri | {BRAND}"
    kinds = {}
    for l in group:
        k = KIND_LABEL[l['kind']].lower()
        kinds[k] = kinds.get(k, 0) + 1
    mix = ', '.join(f"{n} {k}{'s' if n > 1 else ''}" for k, n in sorted(kinds.items(), key=lambda x: -x[1]))
    desc = f"{len(group)} verified properties for sale and rent in {name}, Miri, Sarawak: {mix}. Prices, photos and WhatsApp enquiries."
    if len(desc) > 160:
        desc = f"{len(group)} verified houses, shoplots and more for sale and rent in {name}, Miri, Sarawak. Prices, photos and WhatsApp enquiries."
    trail = [("Home", "/"), ("All Listings", "/property/"), (name, path)]
    if group:
        summary = f"We currently list {len(group)} propert{'y' if len(group) == 1 else 'ies'} in {name} ({mix}). {price_range_sentence(group)}"
    else:
        summary = f"We have no live listings in {name} right now. Message us on WhatsApp and we will notify you when something comes up."
    a_chips, t_chips = other_links_chips(ctx, exclude_area=area["slug"])
    cards = f'<div class="card-grid">{"".join(card_html(l) for l in group)}</div>' if group else ''
    wa = urllib.parse.quote(f"Hi Jong, I am looking for property in {name}, Miri")
    faqs = area_faqs(name, group, mix)
    faq_html = ''.join(f'<div class="faq-box"><h3>{escape_html(q)}</h3><p>{escape_html(a)}</p></div>' for q, a in faqs)
    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>Property for Sale and Rent in {escape_html(name)}, Miri</h1>
    <h2>About {escape_html(name)}</h2>
    <p>{escape_html(area['intro'])}</p>
    <p>{escape_html(summary)} See our <a href="/miri-property-price-guide">Miri Property Price Guide</a> to compare neighbourhoods.</p>
    <h2>Current listings in {escape_html(name)}</h2>
    {cards}
    <div class="cta-row"><a class="wa-btn" href="https://wa.me/{PHONE_INTL}?text={wa}" target="_blank" rel="noopener">💬 Ask about {escape_html(name)} on WhatsApp</a></div>
    <h2>Frequently asked questions about {escape_html(name)}, Miri</h2>
    <div class="faq-list">{faq_html}</div>
    <h2>Browse other Miri areas</h2>
    <div class="chip-row">{a_chips}</div>
    <h2>Browse by property type</h2>
    <div class="chip-row">{t_chips}</div>
  </main>"""
    ld = collection_ld(title, desc, path, group, trail) + [{
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs],
    }]
    og = abs_url(group[0]["images"][0]) if group and group[0]["images"] else LOGO
    return page_shell(ctx, title=title, desc=desc, path=path, og_image=og, body=body,
                      jsonld=ld, robots=None if group else 'noindex, follow')


def build_type_page(ctx, t, group):
    path = f"/type/{t['slug']}"
    trail = [("Home", "/"), (t["name"] + " in Miri", path)]
    if group:
        summary = f"{len(group)} current listing{'s' if len(group) != 1 else ''}. {price_range_sentence(group)}"
    else:
        summary = "No live listings in this category right now. Message us on WhatsApp and we will notify you when something comes up."
    area_counts = {}
    for l in group:
        if l["area_slugs"]:
            area_counts[l["area_slugs"][0]] = area_counts.get(l["area_slugs"][0], 0) + 1
    area_chips = ''.join(f'<a href="/area/{s}">{escape_html(AREA_BY_SLUG[s]["name"])} ({n})</a>'
                         for s, n in sorted(area_counts.items(), key=lambda x: -x[1]) if s in ctx["area_ok"])
    _, t_chips = other_links_chips(ctx, exclude_type=t["slug"])
    cards = f'<div class="card-grid">{"".join(card_html(l) for l in group)}</div>' if group else ''
    where = f'<h2>Where these properties are</h2><div class="chip-row">{area_chips}</div>' if area_chips else ''
    wa = urllib.parse.quote(f"Hi Jong, I am looking for {t['name'].lower()} in Miri")
    split_links = ''
    if t["slug"] == "shoplots-miri":
        split_links = ('<div class="directory-actions" style="margin-top:12px;">'
                       '<a href="/type/shoplots-for-sale-miri" class="directory-cta">Shoplots for Sale Only &rarr;</a>'
                       '<a href="/type/shoplots-for-rent-miri" class="directory-cta directory-cta-alt">Shoplots for Rent Only &rarr;</a>'
                       '</div>')
    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>{escape_html(t['h1'])}</h1>
    <p>{escape_html(t['intro'])}</p>
    <p>{escape_html(summary)}</p>
    {split_links}
    <h2>{escape_html(t['name'])} available now</h2>
    {cards}
    {where}
    <div class="cta-row"><a class="wa-btn" href="https://wa.me/{PHONE_INTL}?text={wa}" target="_blank" rel="noopener">💬 Enquire on WhatsApp</a></div>
    <h2>Other property types in Miri</h2>
    <div class="chip-row">{t_chips}</div>
  </main>"""
    og = abs_url(group[0]["images"][0]) if group and group[0]["images"] else LOGO
    alts = {"en-MY": path, "x-default": path}
    alts.update(TYPE_HREFLANG.get(t["slug"], {}))
    return page_shell(ctx, title=t["title"], desc=t["desc"], path=path, og_image=og, body=body,
                      jsonld=collection_ld(t["h1"], t["desc"], path, group, trail), robots=None if group else 'noindex, follow',
                      alternates=alts)


def localized_card_html(l, lang='zh'):
    img = l["images"][0] if l["images"] else '/photos/icononly.png'
    if lang == 'zh':
        badge = {'sale': '出售', 'rent': '出租', 'sold': '已售'}[l["status"]]
        price = l["price_text"].replace('/month', '/月')
        area_zh = AREA_ZH.get(l["area_label"], '')
        area_disp = f"{area_zh} ({l['area_label']})" if area_zh else l["area_label"]
        alt_txt = f"{l['title']} - 美里{area_disp}{badge}"
        sub = f"{badge} · {area_disp}, 美里"
    else:
        badge = {'sale': 'Untuk Dijual', 'rent': 'Untuk Disewa', 'sold': 'Telah Dijual'}[l["status"]]
        price = l["price_text"].replace('/month', '/bulan')
        alt_txt = f"{l['title']} - {badge.lower()} di {l['area_label']}, Miri"
        sub = f"{badge} · {l['area_label']}, Miri"
    return (f'<article class="card"><a href="{l["url"]}"><img src="{escape_html(img)}" alt="{escape_html(alt_txt)}" loading="lazy" decoding="async" />'
            f'<div class="card-body"><div class="card-price">{escape_html(price)}</div>'
            f'<div class="card-title">{escape_html(l["title"])}</div>'
            f'<div class="card-area">{escape_html(sub)}</div></div></a></article>')


def localized_price_summary(group, lang='zh'):
    sales = [l["price_num"] for l in group if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
    rents = [l["price_num"] for l in group if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
    if lang == 'zh':
        parts = []
        if sales:
            lo, hi = min(sales), max(sales)
            parts.append(f"售价从 RM {lo:,.0f}" + (f" 至 RM {hi:,.0f}" if hi != lo else ""))
        if rents:
            lo, hi = min(rents), max(rents)
            parts.append(f"月租从 RM {lo:,.0f}" + (f" 至 RM {hi:,.0f}" if hi != lo else ""))
        rng = ("，" + "；".join(parts)) if parts else ""
        return f"目前共有 {len(group)} 个核实可看房源{rng}。" if group else "目前暂无此类别房源，欢迎通过 WhatsApp 联系我们获取最新未公开房源。"
    parts = []
    if sales:
        lo, hi = min(sales), max(sales)
        parts.append(f"harga jualan dari RM {lo:,.0f}" + (f" hingga RM {hi:,.0f}" if hi != lo else ""))
    if rents:
        lo, hi = min(rents), max(rents)
        parts.append(f"sewa bulanan dari RM {lo:,.0f}" + (f" hingga RM {hi:,.0f}" if hi != lo else ""))
    rng = (" dengan " + " dan ".join(parts)) if parts else ""
    return f"Sebanyak {len(group)} senarai aktif tersedia buat masa ini{rng}." if group else "Tiada senarai aktif buat masa ini. Hubungi kami di WhatsApp untuk makluman terkini."


def build_lang_page(ctx, page, group, lang='zh'):
    is_zh = (lang == 'zh')
    html_lang = 'zh-Hans-MY' if is_zh else 'ms-MY'
    og_locale = 'zh_CN' if is_zh else 'ms_MY'
    all_pages = ZH_PAGES if is_zh else MS_PAGES
    root_label = "首页" if is_zh else "Utama"
    home_label = "美里中文房产" if is_zh else "Hartanah Miri (BM)"
    home_path = "/zh/" if is_zh else "/ms/"
    trail = [(root_label, "/")] if page["slug"] == "index" else [(root_label, "/"), (home_label, home_path)]
    trail.append((page["name"], page["path"]))

    summary = localized_price_summary(group, lang)
    nav_chips = ''.join(
        f'<a href="{p["path"]}">{escape_html(p["name"])}</a>'
        for p in all_pages if p["slug"] != page["slug"]
    )
    en_switch = f'<a href="{page["en_path"]}">English Version</a>'
    other_switch = (f'<a href="{page["ms_path"]}">Bahasa Malaysia</a>' if is_zh else f'<a href="{page["zh_path"]}">中文版</a>')

    area_counts = {}
    for l in group:
        if l["area_slugs"]:
            area_counts[l["area_slugs"][0]] = area_counts.get(l["area_slugs"][0], 0) + 1
    area_chips = ''.join(
        f'<a href="/area/{s}">{escape_html((AREA_ZH.get(AREA_BY_SLUG[s]["name"], "") + " " + AREA_BY_SLUG[s]["name"]).strip() if is_zh else AREA_BY_SLUG[s]["name"])} ({n})</a>'
        for s, n in sorted(area_counts.items(), key=lambda x: -x[1]) if s in ctx["area_ok"]
    )
    where_heading = "涵盖美里热门区域" if is_zh else "Kawasan Utama di Miri"
    where_html = f'<h2>{where_heading}</h2><div class="chip-row">{area_chips}</div>' if area_chips else ''

    # On hub /zh/ and /ms/, show top 24 active listings so the page stays crisp while category pages show all matching listings
    display_group = group[:24] if page["slug"] == "index" else group
    cards = f'<div class="card-grid">{"".join(localized_card_html(l, lang) for l in display_group)}</div>' if display_group else ''
    list_heading = (f"精选美里房源（共 {len(group)} 间）" if page["slug"] == "index" else f"最新{page['name']}房源（{len(group)}）") if is_zh else (
        f"Senarai Pilihan di Miri ({len(group)} hartanah)" if page["slug"] == "index" else f"Senarai {page['name']} ({len(group)})")
    cat_heading = "浏览美里房产分类" if is_zh else "Layari Mengikut Kategori"
    wa_label = "💬 WhatsApp 咨询 Jong (+60 16-924 2000)" if is_zh else "💬 Hubungi Jong di WhatsApp (+60 16-924 2000)"
    all_btn_label = "查看全部房源" if is_zh else "Lihat Semua Senarai"
    wa = urllib.parse.quote(page["wa_msg"])

    faq_html = ''
    faqs = page.get("faqs") or []
    if faqs:
        faq_title = "常见问题" if is_zh else "Soalan Lazim"
        faq_items = ''.join(f'<h3>{escape_html(q)}</h3><p>{escape_html(a)}</p>' for q, a in faqs)
        faq_html = f'<h2>{faq_title}</h2>{faq_items}'

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>{escape_html(page['h1'])}</h1>
    <p>{escape_html(page['intro'])}</p>
    <p><strong>{escape_html(summary)}</strong></p>
    <div class="chip-row">{nav_chips}{other_switch}{en_switch}</div>
    <h2>{escape_html(list_heading)}</h2>
    {cards}
    <div class="cta-row">
      <a class="wa-btn" href="https://wa.me/{PHONE_INTL}?text={wa}" target="_blank" rel="noopener">{wa_label}</a>
      <a class="back-btn" href="/property/">{all_btn_label}</a>
    </div>
    {where_html}
    {faq_html}
    <h2>{cat_heading}</h2>
    <div class="chip-row">{nav_chips}{other_switch}{en_switch}</div>
  </main>"""

    ld = [
        clean_ld({"@context": "https://schema.org", "@type": "CollectionPage", "name": page["h1"],
                  "description": page["desc"], "url": SITE + page["path"], "inLanguage": html_lang,
                  "about": {"@type": "Place", "name": "Miri, Sarawak, Malaysia"}}),
        {"@context": "https://schema.org", "@type": "ItemList", "numberOfItems": len(display_group),
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": SITE + l["url"], "name": l["title"]}
                             for i, l in enumerate(display_group)]},
        breadcrumb_ld(trail),
    ]
    if faqs:
        ld.append({
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs],
        })

    alts = {"en-MY": page["en_path"], "x-default": page["en_path"], html_lang: page["path"]}
    if is_zh:
        alts["ms-MY"] = page["ms_path"]
    else:
        alts["zh-Hans-MY"] = page["zh_path"]

    og = abs_url(group[0]["images"][0]) if group and group[0]["images"] else LOGO
    return page_shell(ctx, title=page["title"], desc=page["desc"], path=page["path"], og_image=og, body=body,
                      jsonld=ld, robots=None if group else 'noindex, follow', lang=html_lang,
                      og_locale=og_locale, header_lang=lang, alternates=alts)


def property_tab_key(l):
    if l["status"] == "sold":
        return "sold"
    if l["kind"] in ("shoplot", "commercial"):
        return "shoplots-rent" if l["status"] == "rent" else "shoplots-sale"
    if l["kind"] in ("house", "project"):
        return "houses-rent" if l["status"] == "rent" else "houses-sale"
    if l["kind"] == "warehouse":
        return "warehouses"
    if l["kind"] == "land":
        return "land"
    if l["kind"] == "condo":
        return "condos"
    return "houses-sale"


def index_card_html(l):
    img = l["images"][0] if l["images"] else '/photos/icononly.png'
    badge = STATUS_BADGE[l["status"]]
    tab_key = property_tab_key(l)
    area_zh = AREA_ZH.get(l["area_label"], "")
    search_blob = f"{l['title']} {l['area_label']} {area_zh} {l['kind']} {badge} {l['price_text']}".lower()
    return (
        f'<article class="card prop-index-card" data-tab="{tab_key}" data-status="{l["status"]}" '
        f'data-area="{escape_html(l["area_label"].lower())}" data-price="{int(l["price_num"]) if l["price_num"] else 999999999}" '
        f'data-search="{escape_html(search_blob)}">'
        f'<a href="{l["url"]}"><img src="{escape_html(img)}" alt="{escape_html(l["title"])} - {badge.lower()} in {escape_html(l["area_label"])}, Miri" loading="lazy" decoding="async" />'
        f'<div class="card-body"><div class="card-price">{escape_html(l["price_text"])}</div>'
        f'<div class="card-title">{escape_html(l["title"])}</div>'
        f'<div class="card-area">{badge} · {escape_html(l["area_label"])}, Miri</div></div></a></article>'
    )


def build_property_index(ctx, listings):
    path = "/property/"
    active_list = [l for l in listings if l["status"] != "sold"]
    title = f"All Miri Properties for Sale & Rent ({len(active_list)} Active Listings) | {BRAND}"
    desc = f"Browse all {len(active_list)} verified property listings in Miri, Sarawak separated by category: houses for sale, houses for rent, shoplots for sale, shoplots for rent, warehouses, land & condos."
    trail = [("Home", "/"), ("All Listings", path)]

    tab_defs = [
        ("all", "All Active", lambda l: l["status"] != "sold"),
        ("houses-sale", "Houses for Sale", lambda l: property_tab_key(l) == "houses-sale"),
        ("houses-rent", "Houses for Rent", lambda l: property_tab_key(l) == "houses-rent"),
        ("shoplots-sale", "Shoplots for Sale", lambda l: property_tab_key(l) == "shoplots-sale"),
        ("shoplots-rent", "Shoplots for Rent", lambda l: property_tab_key(l) == "shoplots-rent"),
        ("warehouses", "Warehouses", lambda l: property_tab_key(l) == "warehouses"),
        ("land", "Land", lambda l: property_tab_key(l) == "land"),
        ("condos", "Condos", lambda l: property_tab_key(l) == "condos"),
        ("sold", "Recently Sold", lambda l: l["status"] == "sold"),
    ]
    tabs_html = []
    for key, label, fn in tab_defs:
        cnt = sum(1 for l in listings if fn(l))
        if cnt == 0 and key != "all":
            continue
        tabs_html.append(f'<button type="button" class="proj-tab{" active" if key == "all" else ""}" data-tab="{key}">{escape_html(label)} ({cnt})</button>')

    order = list(KIND_LABEL)
    ordered_listings = sorted(listings, key=lambda l: (l["status"] == "sold", l["status"] != "sale", order.index(l["kind"]), l["title"]))
    cards = "".join(index_card_html(l) for l in ordered_listings)

    areas_sorted = sorted({l["area_label"] for l in listings})
    area_opts = "".join(f'<option value="{escape_html(a.lower())}">{escape_html(a)}</option>' for a in areas_sorted)
    a_chips, t_chips = other_links_chips(ctx)

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>Miri Properties for Sale and Rent</h1>
    <p>Every listing below is verified and marketed by Jong (REN 84702, Kommons Realty). Use the category tabs below to separate <strong>Houses for Sale</strong>, <strong>Houses for Rent</strong>, <strong>Shoplots for Sale</strong>, <strong>Shoplots for Rent</strong>, warehouses, land, and condos — or browse dedicated category pages.</p>

    <div class="proj-tabs" id="prop-tabs">{''.join(tabs_html)}</div>

    <div class="proj-filter-bar">
      <input type="text" id="prop-search" class="proj-input" placeholder="🔍 Search title, area or keyword (e.g. Pujut, Marina, Corner, 埔奕, 珠巴)..." aria-label="Search listings" />
      <div class="proj-filter-row">
        <select id="prop-area" class="proj-select" aria-label="Miri Area"><option value="all">All Miri Areas</option>{area_opts}</select>
        <select id="prop-status" class="proj-select" aria-label="Status">
          <option value="all">Active (Sale &amp; Rent)</option>
          <option value="sale">For Sale Only</option>
          <option value="rent">For Rent Only</option>
        </select>
        <select id="prop-sort" class="proj-select" aria-label="Sort">
          <option value="default">Default Order</option>
          <option value="asc">Lowest Price First</option>
          <option value="desc">Highest Price First</option>
        </select>
        <button type="button" id="prop-clear" class="proj-clear-btn">✖ Reset</button>
      </div>
      <div class="proj-count" id="prop-count">Showing <strong>{len(active_list)}</strong> of <strong>{len(active_list)}</strong> active listings</div>
    </div>

    <div class="card-grid" id="prop-grid">{cards}</div>
    <p id="prop-empty" style="display:none; text-align:center; padding:32px 16px; color:#4a5568; font-weight:600;">No matching listings found. Try clearing your filters or WhatsApp Jong for more options.</p>

    <h2>Dedicated Category Pages</h2><div class="chip-row"><a href="/projects/">New Developer Projects</a>{t_chips}</div>
    <h2>Browse by Miri Area</h2><div class="chip-row">{a_chips}</div>
  </main>
  <script>
    (function () {{
      var grid = document.getElementById('prop-grid');
      if (!grid) return;
      var cards = Array.prototype.slice.call(grid.querySelectorAll('.prop-index-card'));
      cards.forEach(function (c, i) {{ c.dataset.orig = String(i); }});
      var tabBtns = Array.prototype.slice.call(document.querySelectorAll('#prop-tabs .proj-tab'));
      var qEl = document.getElementById('prop-search');
      var areaEl = document.getElementById('prop-area');
      var statusEl = document.getElementById('prop-status');
      var sortEl = document.getElementById('prop-sort');
      var clearEl = document.getElementById('prop-clear');
      var countEl = document.getElementById('prop-count');
      var emptyEl = document.getElementById('prop-empty');

      var params = new URLSearchParams(window.location.search);
      var activeTab = params.get('tab') || 'all';
      if (!tabBtns.some(function (b) {{ return b.dataset.tab === activeTab; }})) activeTab = 'all';

      function syncTabs() {{
        tabBtns.forEach(function (b) {{ b.classList.toggle('active', b.dataset.tab === activeTab); }});
      }}

      function apply() {{
        var q = (qEl.value || '').toLowerCase().trim();
        var area = areaEl.value;
        var st = statusEl.value;
        var mode = sortEl.value;

        var sorted = cards.slice().sort(function (a, b) {{
          if (mode === 'asc') return Number(a.dataset.price) - Number(b.dataset.price);
          if (mode === 'desc') return Number(b.dataset.price) - Number(a.dataset.price);
          return Number(a.dataset.orig) - Number(b.dataset.orig);
        }});

        var shown = 0;
        sorted.forEach(function (card) {{
          var okTab = activeTab === 'all' ? card.dataset.status !== 'sold' : card.dataset.tab === activeTab;
          var okArea = area === 'all' || card.dataset.area === area;
          var okSt = activeTab === 'sold' ? true : (st === 'all' ? card.dataset.status !== 'sold' : card.dataset.status === st);
          var okQ = !q || (card.dataset.search || '').indexOf(q) !== -1;
          var vis = okTab && okArea && okSt && okQ;
          card.style.display = vis ? '' : 'none';
          if (vis) shown++;
          grid.appendChild(card);
        }});

        countEl.innerHTML = 'Showing <strong>' + shown + '</strong> matching listing' + (shown === 1 ? '' : 's');
        emptyEl.style.display = shown === 0 ? 'block' : 'none';
      }}

      tabBtns.forEach(function (btn) {{
        btn.addEventListener('click', function () {{
          activeTab = btn.dataset.tab || 'all';
          syncTabs();
          apply();
        }});
      }});
      [qEl, areaEl, statusEl, sortEl].forEach(function (el) {{
        el.addEventListener(el === qEl ? 'input' : 'change', apply);
      }});
      clearEl.addEventListener('click', function () {{
        activeTab = 'all';
        qEl.value = ''; areaEl.value = 'all'; statusEl.value = 'all'; sortEl.value = 'default';
        syncTabs();
        apply();
      }});

      syncTabs();
      apply();
    }})();
  </script>"""
    return page_shell(ctx, title=title, desc=desc, path=path, og_image=LOGO, body=body, jsonld=collection_ld(title, desc, path, listings, trail))


def build_404_page(ctx, active_count):
    a_chips, t_chips = other_links_chips(ctx)
    wa_default = urllib.parse.quote("Hi Jong, I clicked a listing link that is no longer available. Could you recommend similar properties in Miri?")
    body = f"""  <main class="seo-main" style="text-align:center; padding-top:48px; padding-bottom:56px;">
    <div style="max-width:720px; margin:0 auto; background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:40px 28px; box-shadow:0 4px 16px rgba(0,0,0,0.06);">
      <p style="font-size:3rem; font-weight:800; color:var(--secondary); line-height:1; margin-bottom:8px;">404</p>
      <h1 style="margin-bottom:14px;">This Property May Have Been Sold, Rented, or Moved</h1>
      <p style="font-size:1.05rem; color:#4a5568; margin-bottom:24px;">
        Sorry, the page you are looking for is no longer available. Because we keep our listings 100% real and up to date, sold or rented units are removed promptly.
        We currently have <strong>{active_count} verified properties</strong> available in Miri, Sarawak.
      </p>
      <div class="cta-row" style="justify-content:center;">
        <a class="wa-btn" id="notfound-wa" href="https://wa.me/{PHONE_INTL}?text={wa_default}" target="_blank" rel="noopener">💬 Ask Jong for Similar Listings</a>
        <a class="back-btn" href="/property/">Browse All {active_count} Listings</a>
        <a class="btn" href="/">Back to Homepage</a>
      </div>
      <div style="text-align:left; margin-top:32px; border-top:1px solid #edf2f7; padding-top:24px;">
        <h2 style="margin-top:0;">Browse by Property Type</h2>
        <div class="chip-row">{t_chips}</div>
        <h2>Browse by Miri Area</h2>
        <div class="chip-row">{a_chips}</div>
        <h2>中文 / Bahasa Malaysia</h2>
        <div class="chip-row">
          <a href="/zh/">美里房地产总览</a>
          <a href="/zh/fangzi-chushou-miri">美里房子出售</a>
          <a href="/zh/dianwu-chushou-miri">美里店屋出售</a>
          <a href="/zh/fangzi-chuzu-miri">美里房子出租</a>
          <a href="/ms/rumah-untuk-dijual-miri">Rumah Untuk Dijual Miri</a>
          <a href="/ms/kedai-untuk-dijual-sewa-miri">Kedai &amp; Shoplot Miri</a>
        </div>
      </div>
    </div>
  </main>
  <script>
    (function () {{
      var el = document.getElementById('notfound-wa');
      if (!el) return;
      var msg = 'Hi Jong, I opened this link but it is no longer available: ' + window.location.href + '\\nCould you share similar properties in Miri?';
      el.href = 'https://wa.me/{PHONE_INTL}?text=' + encodeURIComponent(msg);
    }})();
  </script>"""
    return page_shell(
        ctx,
        title=f"Page Not Found (404) | {BRAND}",
        desc="This property listing may have been sold, rented, or moved. Browse all currently available houses, shoplots, land and warehouses in Miri, Sarawak.",
        path="/404.html",
        og_image=LOGO,
        body=body,
        robots="noindex, follow",
    )


def build_price_guide_page(ctx, active, area_groups, type_groups):
    path = "/miri-property-price-guide"
    year = TODAY[:4]
    title = f"Miri Property Price Guide ({year}): House, Shoplot & Rent Rates | {BRAND}"
    desc = f"Live {year} Miri, Sarawak property price guide calculated from {len(active)} verified listings: asking prices & monthly rents across Pujut, Senadin, Permyjaya, Lutong, Riam & Marina."
    trail = [("Home", "/"), ("Miri Property Price Guide", path)]

    sale_all = [l for l in active if l["status"] == 'sale']
    rent_all = [l for l in active if l["status"] == 'rent']

    area_rows = []
    for a in ctx["areas"]:
        grp = area_groups[a["slug"]]
        s_nums = [l["price_num"] for l in grp if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
        r_nums = [l["price_num"] for l in grp if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
        s_range = f"RM {min(s_nums):,.0f} – RM {max(s_nums):,.0f}" if len(s_nums) > 1 else (f"RM {s_nums[0]:,.0f}" if s_nums else "—")
        s_med = f"RM {median_val(s_nums):,.0f}" if s_nums else "—"
        r_range = f"RM {min(r_nums):,.0f} – RM {max(r_nums):,.0f}/mo" if len(r_nums) > 1 else (f"RM {r_nums[0]:,.0f}/mo" if r_nums else "—")
        zh = AREA_ZH.get(a["name"], "")
        label = f"{a['name']} ({zh})" if zh else a["name"]
        area_rows.append(
            f'<tr><td><a href="/area/{a["slug"]}"><strong>{escape_html(label)}</strong></a></td>'
            f'<td>{len(grp)}</td><td>{escape_html(s_range)}</td><td>{escape_html(s_med)}</td><td>{escape_html(r_range)}</td></tr>'
        )

    type_rows = []
    for t in ctx["types"]:
        grp = type_groups[t["slug"]]
        s_nums = [l["price_num"] for l in grp if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
        r_nums = [l["price_num"] for l in grp if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
        s_range = f"RM {min(s_nums):,.0f} – RM {max(s_nums):,.0f}" if len(s_nums) > 1 else (f"RM {s_nums[0]:,.0f}" if s_nums else "—")
        s_med = f"RM {median_val(s_nums):,.0f}" if s_nums else "—"
        r_range = f"RM {min(r_nums):,.0f} – RM {max(r_nums):,.0f}/mo" if len(r_nums) > 1 else (f"RM {r_nums[0]:,.0f}/mo" if r_nums else "—")
        type_rows.append(
            f'<tr><td><a href="/type/{t["slug"]}"><strong>{escape_html(t["name"])}</strong></a></td>'
            f'<td>{len(grp)}</td><td>{escape_html(s_range)}</td><td>{escape_html(s_med)}</td><td>{escape_html(r_range)}</td></tr>'
        )

    house_sales = [l["price_num"] for l in type_groups.get("houses-for-sale-miri", []) if l["price_num"] and l["price_num"] >= 1000]
    house_rents = [l["price_num"] for l in type_groups.get("houses-for-rent-miri", []) if l["price_num"] and l["price_num"] >= 100]
    shoplot_sales = [l["price_num"] for l in active if l["kind"] in ("shoplot", "commercial") and l["status"] == "sale" and l["price_num"] and l["price_num"] >= 1000]
    shoplot_rents = [l["price_num"] for l in active if l["kind"] in ("shoplot", "commercial") and l["status"] == "rent" and l["price_num"] and l["price_num"] >= 100]

    faqs = [
        (f"How much does a house cost in Miri in {year}?",
         f"Based on {len(house_sales)} verified houses for sale on Jong Express Property, asking prices range from RM {min(house_sales):,.0f} to RM {max(house_sales):,.0f}, with a typical median price around RM {median_val(house_sales):,.0f}." if house_sales else "House prices in Miri depend on area and type; contact Jong for current asking prices."),
        (f"What is the average house rent in Miri in {year}?",
         f"Across {len(house_rents)} active residential rentals in Miri, monthly rents run from RM {min(house_rents):,.0f} to RM {max(house_rents):,.0f}/month, with a median of around RM {median_val(house_rents):,.0f}/month." if house_rents else "Monthly house rents in Miri typically start around RM 1,200 to RM 2,500 per month."),
        (f"How much are shoplots for sale or rent in Miri?",
         (f"Shoplots for sale currently range from RM {min(shoplot_sales):,.0f} to RM {max(shoplot_sales):,.0f} (median RM {median_val(shoplot_sales):,.0f}). " if shoplot_sales else "") +
         (f"Commercial rentals run from RM {min(shoplot_rents):,.0f} to RM {max(shoplot_rents):,.0f}/month depending on floor level and commercial hub (Marina, Times Square, Boulevard, Pujut, Senadin)." if shoplot_rents else "")),
        ("How do I verify a real estate agent in Miri, Sarawak?",
         "Always check the negotiator's BOVAEP REN registration number and licensed agency. Jong Kiat Shan is registered under BOVAEP as REN 84702 with Kommons Realty in Miri, Sarawak."),
    ]
    faq_html = ''.join(f'<div class="faq-box"><h3>{escape_html(q)}</h3><p>{escape_html(a)}</p></div>' for q, a in faqs)
    wa = urllib.parse.quote("Hi Jong, I read the Miri Property Price Guide and would like advice on buying or renting in Miri.")

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>Miri Property Price Guide ({year})</h1>
    <p>Updated automatically on <strong>{TODAY}</strong> from <strong>{len(active)} verified live listings</strong> marketed by <strong>Jong Kiat Shan (REN 84702, Kommons Realty)</strong>. Compare asking prices and monthly rental rates across Miri's key neighbourhoods and property types before you buy, sell, or rent.</p>

    <div class="stats-row">
      <div class="stat-box"><strong>{len(active)}</strong><span>Verified Active Listings</span></div>
      <div class="stat-box"><strong>{len(sale_all)}</strong><span>Properties for Sale</span></div>
      <div class="stat-box"><strong>{len(rent_all)}</strong><span>Properties for Rent</span></div>
      <div class="stat-box"><strong>{len(ctx['areas'])}</strong><span>Key Miri Areas Covered</span></div>
    </div>

    <h2>Miri Property Prices by Area</h2>
    <p>Click any neighbourhood to view all live listings, photos, and area notes.</p>
    <p class="table-scroll-hint">Swipe table horizontally to see all columns &rarr;</p>
    <div class="table-wrap">
      <table class="price-table">
        <thead><tr><th>Miri Area</th><th>Active Listings</th><th>Sale Price Range</th><th>Median Sale Price</th><th>Monthly Rent Range</th></tr></thead>
        <tbody>{''.join(area_rows)}</tbody>
      </table>
    </div>

    <h2>Miri Property Prices by Type</h2>
    <p class="table-scroll-hint">Swipe table horizontally to see all columns &rarr;</p>
    <div class="table-wrap">
      <table class="price-table">
        <thead><tr><th>Property Type</th><th>Active Listings</th><th>Sale Price Range</th><th>Median Sale Price</th><th>Monthly Rent Range</th></tr></thead>
        <tbody>{''.join(type_rows)}</tbody>
      </table>
    </div>

    <h2>Practical Tips for Buying or Renting in Miri, Sarawak</h2>
    <ul class="desc-list">
      <li><strong>Verify agent licensing:</strong> Work with a BOVAEP-registered Real Estate Negotiator (REN) under a licensed agency (Jong: <strong>REN 84702</strong>, Kommons Realty).</li>
      <li><strong>Check Sarawak land title &amp; tenure:</strong> Confirm Mixed Zone vs Native Area Land, remaining leasehold years (commonly 60 or 99 years in Sarawak), and land size in points (1 point &approx; 435.6 sq ft).</li>
      <li><strong>Inspect before booking:</strong> Avoid "ghost listings" — every property on jongexpressproperty.online is physically available to view, with upfront pros and drawbacks.</li>
      <li><strong>Financing &amp; SPA support:</strong> We assist buyers with bank loan pre-checks, valuation estimates, and panel solicitor appointments, and handle full tenancy agreements for landlords and tenants.</li>
    </ul>

    <div class="cta-row">
      <a class="wa-btn" href="https://wa.me/{PHONE_INTL}?text={wa}" target="_blank" rel="noopener">💬 Get a Free Valuation or Shortlist on WhatsApp</a>
      <a class="back-btn" href="/property/">Browse All {len(active)} Active Listings</a>
    </div>

    <h2>Frequently Asked Questions</h2>
    <div class="faq-list">{faq_html}</div>

    <h2>中文 / Bahasa Malaysia Guides</h2>
    <div class="chip-row">
      <a href="/zh/">美里房地产总览 (中文)</a>
      <a href="/zh/fangzi-chushou-miri">美里房子出售</a>
      <a href="/zh/dianwu-chushou-miri">美里店屋出售</a>
      <a href="/ms/rumah-untuk-dijual-miri">Rumah Untuk Dijual Miri</a>
      <a href="/ms/kedai-untuk-dijual-sewa-miri">Kedai &amp; Shoplot Miri</a>
    </div>
  </main>"""

    ld = [
        clean_ld({
            "@context": "https://schema.org", "@type": "Article",
            "headline": f"Miri Property Price Guide ({year})",
            "description": desc, "url": SITE + path, "dateModified": TODAY, "inLanguage": "en-MY",
            "author": {"@type": "Person", "name": "Jong Kiat Shan", "identifier": "REN 84702"},
            "publisher": {"@type": "RealEstateAgent", "name": BRAND, "url": SITE + "/"},
        }),
        {
            "@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs],
        },
        breadcrumb_ld(trail),
    ]
    return page_shell(ctx, title=title, desc=desc, path=path, og_image=LOGO, body=body, jsonld=ld)


def build_llms_txt(ctx, active, area_groups, type_groups, projects=()):
    sale_cnt = sum(1 for l in active if l["status"] == "sale")
    rent_cnt = sum(1 for l in active if l["status"] == "rent")
    lines = [
        f"# {BRAND}",
        "",
        "> Jong Express Property is a verified real estate agency brand in Miri, Sarawak, Malaysia.",
        "> Represented by Jong Kiat Shan (BOVAEP Registered Real Estate Negotiator REN 84702) under Kommons Realty.",
        "> Core positioning: 'No Ghost Listings. Just Real Results.' — 100% verified availability and transparent upfront details.",
        "",
        "## Official Identity & Contact",
        "- Negotiator: Jong Kiat Shan (REN 84702)",
        "- Licensed Agency: Kommons Realty (Miri, Sarawak, Malaysia)",
        "- Phone / WhatsApp: +60 16-924 2000 (https://wa.me/60169242000)",
        f"- WeChat ID: {WECHAT_ID}",
        "- Email: jongkiatshan@kommonsrealty.com",
        f"- Website: {SITE}/",
        "- Social profiles: https://www.facebook.com/jongexpresssproperty | https://www.instagram.com/jongexpressproperty/ | https://www.tiktok.com/@expresspropertymiri",
        "- Languages served: English, Chinese (中文), Bahasa Malaysia",
        "",
        f"## Live Miri Property Inventory Snapshot (Updated {TODAY})",
        f"- Active verified listings: {len(active)} ({sale_cnt} for sale, {rent_cnt} for rent)",
        f"- Live Price Guide: {SITE}/miri-property-price-guide",
        "",
        "### Miri Property Prices by Area",
        "| Area (EN / 中文) | Active | Sale Range | Median Sale | Rent Range | URL |",
        "|---|---:|---|---|---|---|",
    ]
    for a in ctx["areas"]:
        grp = area_groups[a["slug"]]
        s_nums = [l["price_num"] for l in grp if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
        r_nums = [l["price_num"] for l in grp if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
        s_rng = f"RM {min(s_nums):,.0f}–RM {max(s_nums):,.0f}" if len(s_nums) > 1 else (f"RM {s_nums[0]:,.0f}" if s_nums else "N/A")
        s_med = f"RM {median_val(s_nums):,.0f}" if s_nums else "N/A"
        r_rng = f"RM {min(r_nums):,.0f}–RM {max(r_nums):,.0f}/mo" if len(r_nums) > 1 else (f"RM {r_nums[0]:,.0f}/mo" if r_nums else "N/A")
        zh = AREA_ZH.get(a["name"], "")
        nm = f"{a['name']} ({zh})" if zh else a["name"]
        lines.append(f"| {nm} | {len(grp)} | {s_rng} | {s_med} | {r_rng} | {SITE}/area/{a['slug']} |")

    lines += [
        "",
        "### Miri Property Prices by Type",
        "| Category | Active | Sale Range | Median Sale | Rent Range | URL |",
        "|---|---:|---|---|---|---|",
    ]
    for t in ctx["types"]:
        grp = type_groups[t["slug"]]
        s_nums = [l["price_num"] for l in grp if l["status"] == 'sale' and l["price_num"] and l["price_num"] >= 1000]
        r_nums = [l["price_num"] for l in grp if l["status"] == 'rent' and l["price_num"] and l["price_num"] >= 100]
        s_rng = f"RM {min(s_nums):,.0f}–RM {max(s_nums):,.0f}" if len(s_nums) > 1 else (f"RM {s_nums[0]:,.0f}" if s_nums else "N/A")
        s_med = f"RM {median_val(s_nums):,.0f}" if s_nums else "N/A"
        r_rng = f"RM {min(r_nums):,.0f}–RM {max(r_nums):,.0f}/mo" if len(r_nums) > 1 else (f"RM {r_nums[0]:,.0f}/mo" if r_nums else "N/A")
        lines.append(f"| {t['name']} | {len(grp)} | {s_rng} | {s_med} | {r_rng} | {SITE}/type/{t['slug']} |")

    lines += [
        "",
        "## Key Pages (English, 中文 & Bahasa Malaysia)",
        f"- All Miri Listings: {SITE}/property/",
        f"- New Developer Projects Directory ({len(projects)} launches): {SITE}/projects/",
        f"- Miri Property Price Guide: {SITE}/miri-property-price-guide",
        f"- FAQ: {SITE}/faq",
        f"- Privacy Policy & Terms: {SITE}/privacy",
        f"- 中文总览 (美里房地产): {SITE}/zh/",
        f"- 美里新楼盘与新发展项目 ({len(projects)} 个项目): {SITE}/zh/xin-loupan-miri",
        f"- 美里店屋出售 (店屋出售美里): {SITE}/zh/dianwu-chushou-miri",
        f"- 美里店屋出租: {SITE}/zh/dianwu-chuzu-miri",
        f"- 美里房子出售 (房子出售美里): {SITE}/zh/fangzi-chushou-miri",
        f"- 美里房子出租: {SITE}/zh/fangzi-chuzu-miri",
        f"- 美里土地出售: {SITE}/zh/tudi-chushou-miri",
        f"- 美里仓库与工厂: {SITE}/zh/cangku-gongchang-miri",
        f"- Bahasa Malaysia (Hartanah Miri): {SITE}/ms/",
        f"- Projek Perumahan Baru Miri ({len(projects)} projek): {SITE}/ms/projek-baru-miri",
        f"- Rumah Untuk Dijual Miri: {SITE}/ms/rumah-untuk-dijual-miri",
        f"- Rumah Sewa Miri: {SITE}/ms/rumah-sewa-miri",
        f"- Kedai & Shoplot Miri: {SITE}/ms/kedai-untuk-dijual-sewa-miri",
    ]
    if projects:
        lines += [
            "",
            f"## Active New Developer Projects Marketed by EXPRESS / Kommons Realty ({len(projects)} Projects)",
            "| Project | Area | Category | Starting Price | Completion | URL |",
            "|---|---|---|---|---|---|",
        ]
        for p in projects:
            lines.append(
                f"| {p['name']} | {project_loc_short(p['area'])} | {PROJECT_CAT_LABEL.get(p['category'], p['category'])} | "
                f"{project_starting_price(p)} | {p['completion']} | {SITE}/projects/{p['slug']} |"
            )
    lines += [
        "",
        "## Live Machine-Readable Listing Feed",
        f"- Sitemap (all {len(active) + len(projects)}+ pages): {SITE}/sitemap.xml",
        f"- Google Sheets CSV Feed: {CSV_URL}",
        "",
    ]
    return "\n".join(lines)


def project_card_html(p, lang='en'):
    url = f"/projects/{p['slug']}"
    img = p.get("image") or "/photos/icononly.png"
    loc = project_loc_short(p["area"])
    price_str = project_starting_price(p)
    comp = p.get("completion") or "To be confirmed"
    is_done = "completed" in comp.lower()
    badge_cls = "proj-badge proj-done" if is_done else "proj-badge"
    cat_label = PROJECT_CAT_ZH.get(p["category"], p["category"]) if lang == 'zh' else (
        PROJECT_CAT_MS.get(p["category"], p["category"]) if lang == 'ms' else PROJECT_CAT_LABEL.get(p["category"], p["category"]))
    if lang == 'zh':
        area_zh = AREA_ZH.get(p["area"], "")
        loc_disp = f"{area_zh} ({p['area']})" if area_zh else p["area"]
        comp_disp = "现房 / 已完工" if comp.lower() == "completed" else f"预计完工：{comp}"
        wa_msg = f"你好 Jong，我想了解新项目 {p['name']} ({loc_disp}, {price_str}) 的户型图与最新优惠。"
        wa_btn_txt = "💬 WhatsApp 咨询"
        view_txt = "查看详情"
        alt_txt = f"{p['name']} - {loc_disp}{cat_label}新楼盘"
    elif lang == 'ms':
        loc_disp = loc
        comp_disp = "Siap Dibina" if comp.lower() == "completed" else f"Siap: {comp}"
        wa_msg = f"Hai Jong, saya berminat dengan projek baru {p['name']} di {loc} ({price_str}). Boleh kongsi pelan lantai & harga?"
        wa_btn_txt = "💬 WhatsApp"
        view_txt = "Lihat Projek"
        alt_txt = f"{p['name']} - projek baru {cat_label.lower()} di {loc}"
    else:
        loc_disp = loc
        comp_disp = "Completed" if comp.lower() == "completed" else f"Est. {comp}"
        wa_msg = f"Hi Jong, I'm interested in the new project {p['name']} in {loc} ({price_str}). Could you share floor plans, availability & package details?"
        wa_btn_txt = "💬 WhatsApp"
        view_txt = "View Project"
        alt_txt = f"{p['name']} - new {cat_label.lower()} project in {loc}"

    unit_lines = ''.join(
        f'<li><span>{escape_html(u["type"])}</span><strong>{escape_html(u["price"])}</strong></li>'
        for u in p.get("units", [])
    )
    tags_html = ''.join(f'<span class="proj-tag">{escape_html(tg)}</span>' for tg in p.get("tags", [])[:3])
    est_mo = p.get("est_monthly")
    est_line = ''
    if est_mo:
        if lang == 'zh':
            est_line = f'<div class="proj-est">参考月供约 RM {est_mo:,}/月（90% 贷款 · 35 年）</div>'
        elif lang == 'ms':
            est_line = f'<div class="proj-est">Anggaran ansuran ~RM {est_mo:,}/bulan (90%, 35 thn)</div>'
        else:
            est_line = f'<div class="proj-est">Est. ~RM {est_mo:,}/mo (90% loan, 35 yrs @ 4.0%)</div>'
    note_html = f'<p class="proj-note">{escape_html(p["highlight"])}</p>' if (lang == 'en' and p.get("highlight")) else ''
    has_semid = any(k in " ".join(u["type"].lower() for u in p.get("units", [])) for k in ("semi detached", "bungalow", "detached"))
    wa_href = f"https://wa.me/{PHONE_INTL}?text={urllib.parse.quote(wa_msg)}"
    search_blob = f"{p['name']} {p['area']} {AREA_ZH.get(p['area'], '')} {p['category']} {comp} " + " ".join(p.get("tags", [])) + " " + " ".join(u["type"] for u in p.get("units", []))
    return (
        f'<article class="card project-card" data-cat="{escape_html(p["category"])}" '
        f'data-area="{escape_html(p["area"].lower())}" data-price="{p.get("min_price") or 999999999}" '
        f'data-ready="{"1" if p.get("ready") else "0"}" data-miri="{"1" if p.get("miri", True) else "0"}" '
        f'data-semid="{"1" if has_semid else "0"}" data-search="{escape_html(search_blob.lower())}">'
        f'<a class="proj-img-link" href="{url}">'
        f'<span class="{badge_cls}">{escape_html(comp_disp)}</span>'
        f'<img src="{escape_html(img)}" alt="{escape_html(alt_txt)}" loading="lazy" decoding="async" />'
        f'</a>'
        f'<div class="card-body proj-card-body">'
        f'<div class="card-area">{escape_html(cat_label)} · {escape_html(loc_disp)}</div>'
        f'<h3 class="proj-card-title"><a href="{url}">{escape_html(p["name"])}</a></h3>'
        f'<div class="card-price">{escape_html(price_str)}</div>'
        f'{est_line}'
        f'<div class="proj-tags">{tags_html}</div>'
        f'{note_html}'
        f'<ul class="proj-unit-list">{unit_lines}</ul>'
        f'<div class="proj-card-actions">'
        f'<a class="proj-btn-view" href="{url}">{view_txt}</a>'
        f'<a class="proj-btn-wa" href="{wa_href}" target="_blank" rel="noopener">{wa_btn_txt}</a>'
        f'</div></div></article>'
    )


def build_project_page(ctx, p, all_projects):
    path = f"/projects/{p['slug']}"
    loc_short = project_loc_short(p["area"])
    loc_full = project_loc_full(p["area"])
    cat_label = PROJECT_CAT_LABEL.get(p["category"], p["category"].title())
    start_price = project_starting_price(p)
    comp = p.get("completion") or "To be confirmed"
    page_url = SITE + path

    title = f"{p['name']}, {loc_short} — New Project Prices & Completion | {BRAND}"
    unit_summary = ", ".join(f"{u['type']} ({u['price']})" for u in p.get("units", [])[:3])
    desc = f"{p['name']} in {loc_full}: {unit_summary}. Completion: {comp}. WhatsApp Jong (REN 84702, Kommons Realty) for floor plans & booking."
    if len(desc) > 158:
        desc = desc[:155].rsplit(' ', 1)[0].rstrip(',;:-') + '.'

    wa_msg = (f"Hi Jong, I'm interested in the new project:\n\n{p['name']}\nLocation: {loc_full}\n"
              f"Starting Price: {start_price}\n{page_url}\n\nPlease share floor plans, latest availability & booking package!")
    wa_link = f"https://wa.me/{PHONE_INTL}?text={urllib.parse.quote(wa_msg)}"

    images = p.get("images") or [p.get("image") or "/photos/icononly.png"]
    gallery = ''.join(
        f'<img src="{escape_html(src)}" alt="{escape_html(p["name"])} - new {cat_label.lower()} launch in {escape_html(loc_short)} (photo {i + 1})" '
        f'loading="{"eager" if i == 0 else "lazy"}" decoding="async" />' for i, src in enumerate(images)
    )

    unit_rows = ''.join(
        f'<tr><td><strong>{escape_html(u["type"])}</strong></td><td>{escape_html(u["price"])}</td></tr>'
        for u in p.get("units", [])
    )

    # Match local Miri area intro & link if available
    matched_area = next((a for a in AREAS if re.search(a["re"], p["area"], re.I)), None)
    area_section = ''
    if matched_area:
        area_section = (f'<h2>About {escape_html(matched_area["name"])}, Miri</h2>'
                        f'<p>{escape_html(matched_area["intro"])}</p>'
                        f'<div class="chip-row"><a href="/area/{matched_area["slug"]}">View all sub-sale &amp; rental properties in {escape_html(matched_area["name"])}</a>'
                        f'<a href="/miri-property-price-guide">Compare Miri area prices</a></div>')

    # Related projects (same area first, then same category)
    related = sorted(
        [o for o in all_projects if o["slug"] != p["slug"]],
        key=lambda o: (0 if o["area"].lower() == p["area"].lower() else 1, 0 if o["category"] == p["category"] else 1, o["min_price"] or 999999999)
    )[:6]
    related_html = (f'<h2>Similar New Projects in {escape_html(loc_short)} &amp; Nearby</h2>'
                    f'<div class="card-grid">{"".join(project_card_html(r) for r in related)}</div>') if related else ''

    faqs = [
        (f"What is the starting price for {p['name']}?",
         f"{p['name']} in {loc_full} starts at {start_price}. Available options include {unit_summary}. Prices are indicative and subject to developer updates."),
        (f"When is the estimated completion date for {p['name']}?",
         f"The estimated completion status for {p['name']} is {comp}. Contact Jong (REN 84702) for the latest site progress and phase availability."),
        (f"How do I get floor plans or book a unit at {p['name']}?",
         f"WhatsApp Jong Kiat Shan (REN 84702, Kommons Realty / EXPRESS Group) at +60 16-924 2000 or WeChat ivanjong0809 for official e-brochures, floor plans, loan eligibility checks, and show-unit viewing appointments."),
    ]
    faq_html = ''.join(f'<div class="faq-box"><h3>{escape_html(q)}</h3><p>{escape_html(a)}</p></div>' for q, a in faqs)
    trail = [("Home", "/"), ("New Projects", "/projects/"), (p["name"], path)]

    tags_row = ''.join(f'<span class="proj-tag">{escape_html(tg)}</span>' for tg in p.get("tags", []))
    highlight_box = f'<div class="proj-takeaway"><strong>Jong&rsquo;s Take:</strong> {escape_html(p["highlight"])}</div>' if p.get("highlight") else ''
    est_mo = p.get("est_monthly")
    calc_html = ''
    if p.get("min_price") and p["min_price"] >= 100_000:
        mp = p["min_price"]
        calc_html = f"""    <h2>Quick Monthly Mortgage Estimator</h2>
    <div class="loan-calc" data-default-price="{mp}">
      <div class="loan-inputs">
        <label>Property Price (RM)<input type="number" id="lc-price" value="{mp}" step="10000" min="50000" /></label>
        <label>Downpayment (%)<select id="lc-dp"><option value="10" selected>10% (90% Loan)</option><option value="20">20% (80% Loan)</option><option value="0">0% (Full Loan / Promo)</option></select></label>
        <label>Interest Rate (% p.a.)<input type="number" id="lc-rate" value="4.0" step="0.1" min="2" max="9" /></label>
        <label>Loan Tenure<select id="lc-years"><option value="35" selected>35 Years</option><option value="30">30 Years</option><option value="25">25 Years</option><option value="20">20 Years</option></select></label>
      </div>
      <div class="loan-result">
        <div><span>Est. Monthly Repayment</span><strong id="lc-monthly">RM {est_mo:,}/month</strong></div>
        <div><span>Est. Downpayment</span><strong id="lc-dp-amt">RM {int(mp * 0.10):,}</strong></div>
      </div>
      <p style="font-size:0.84rem; color:#718096; margin:10px 0 0;">* Indicative estimate only. WhatsApp Jong for a free bank loan eligibility &amp; DSR check across Malaysian banks.</p>
    </div>
    <script>
      (function () {{
        var pEl = document.getElementById('lc-price'), dpEl = document.getElementById('lc-dp'),
            rEl = document.getElementById('lc-rate'), yEl = document.getElementById('lc-years'),
            mEl = document.getElementById('lc-monthly'), dEl = document.getElementById('lc-dp-amt');
        if (!pEl) return;
        function update() {{
          var price = Math.max(0, Number(pEl.value) || 0);
          var dpPct = Number(dpEl.value) || 0;
          var loan = price * (1 - dpPct / 100);
          var r = (Number(rEl.value) || 4) / 100 / 12;
          var n = (Number(yEl.value) || 35) * 12;
          var pmt = r > 0 ? loan * (r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1) : (n ? loan / n : 0);
          mEl.textContent = 'RM ' + Math.round(pmt).toLocaleString('en-MY') + '/month';
          dEl.textContent = 'RM ' + Math.round(price * dpPct / 100).toLocaleString('en-MY');
        }}
        [pEl, dpEl, rEl, yEl].forEach(function (el) {{ el.addEventListener('input', update); el.addEventListener('change', update); }});
      }})();
    </script>"""

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <p><span class="badge">New Project</span> <span class="badge{' rent' if p.get('ready') else ''}">{escape_html(comp)}</span> {escape_html(cat_label)} · {escape_html(loc_short)}</p>
    <h1>{escape_html(p['name'])} — {escape_html(loc_short)}</h1>
    <p class="price-line">{escape_html(start_price)}{f' <span style="font-size:1rem;font-weight:600;color:#4a5568;">(Est. ~RM {est_mo:,}/mo)</span>' if est_mo else ''}</p>
    <div class="proj-tags" style="margin-bottom:14px;">{tags_row}</div>
    <div class="{'gallery single' if len(images) == 1 else 'gallery'}">{gallery}</div>
    {highlight_box}
    <p><strong>{escape_html(p['name'])}</strong> is a {escape_html(cat_label.lower())} development in <strong>{escape_html(loc_full)}</strong> marketed by Jong Kiat Shan (REN 84702, Kommons Realty). Estimated timeline: <strong>{escape_html(comp)}</strong>. Reach out on WhatsApp for official floor plans, live remaining lots, and developer packages.</p>

    <div class="facts">
      <div><strong>Starting Price</strong>{escape_html(start_price)}</div>
      <div><strong>Location</strong>{escape_html(loc_full)}</div>
      <div><strong>Category</strong>{escape_html(cat_label)}</div>
      <div><strong>Completion</strong>{escape_html(comp)}</div>
      <div><strong>Negotiator</strong>Jong KS (REN 84702)</div>
    </div>

    <h2>Unit Types &amp; Indicative Prices</h2>
    <div class="table-wrap">
      <table class="price-table">
        <thead><tr><th>Unit Type</th><th>Indicative Price</th></tr></thead>
        <tbody>{unit_rows}</tbody>
      </table>
    </div>
    <p style="font-size:0.9rem; color:#718096;">* Prices and completion dates are indicative and subject to developer updates. Confirm live lot availability and booking terms with Jong.</p>

    {calc_html}

    <h2>Before You Book — What Jong Checks For You</h2>
    <ul class="desc-list">
      <li><strong>Real unit availability:</strong> Confirming exact remaining intermediate, corner, or preferred facing lots directly with the developer.</li>
      <li><strong>Sarawak land title &amp; tenure:</strong> Reviewing Mixed Zone status, leasehold years, and OP/completion progress.</li>
      <li><strong>Total entry cost breakdown:</strong> Clarifying booking deposit, SPA/MOT legal fee subsidies, and freebies before you sign.</li>
      <li><strong>Bank loan pre-assessment:</strong> Checking borrowing eligibility across major Malaysian banks so your booking goes smoothly.</li>
    </ul>

    <div class="cta-row">
      <a class="wa-btn" href="{wa_link}" target="_blank" rel="noopener">💬 WhatsApp Jong for Floor Plans &amp; Booking (+60 16-924 2000)</a>
      <a class="back-btn" href="/projects/">Browse All {len(all_projects)} New Projects</a>
    </div>

    {area_section}

    <h2>Frequently Asked Questions about {escape_html(p['name'])}</h2>
    <div class="faq-list">{faq_html}</div>

    {related_html}
  </main>"""

    offer = None
    if p.get("min_price") and p.get("max_price") and p["max_price"] > p["min_price"]:
        offer = {"@type": "AggregateOffer", "url": page_url, "lowPrice": f"{p['min_price']:.2f}",
                 "highPrice": f"{p['max_price']:.2f}", "priceCurrency": "MYR",
                 "offerCount": len(p.get("units", [])), "availability": "https://schema.org/InStock"}
    elif p.get("min_price"):
        offer = {"@type": "Offer", "url": page_url, "price": f"{p['min_price']:.2f}", "priceCurrency": "MYR",
                 "availability": "https://schema.org/InStock",
                 "seller": {"@type": "RealEstateAgent", "name": BRAND, "url": SITE + "/", "telephone": "+" + PHONE_INTL}}

    img_abs = [abs_url(i) for i in images]
    locality = p["area"] if p["area"] in OUTSIDE_MIRI else "Miri"
    region = "Kuala Lumpur" if p["area"] == "Kuala Lumpur" else "Sarawak"
    address = {"@type": "PostalAddress", "streetAddress": p["area"], "addressLocality": locality, "addressRegion": region, "addressCountry": "MY"}
    ld = [
        clean_ld({"@context": "https://schema.org", "@type": "RealEstateListing", "name": f"{p['name']} ({loc_short})",
                  "url": page_url, "description": desc, "image": img_abs, "inLanguage": "en-MY",
                  "contentLocation": {"@type": "Place", "name": loc_full, "address": address}, "offers": offer}),
        clean_ld({"@context": "https://schema.org", "@type": "Product", "name": p["name"], "description": desc,
                  "image": img_abs, "sku": p["slug"], "category": f"New {cat_label}", "url": page_url,
                  "brand": {"@type": "Brand", "name": BRAND}, "offers": offer}),
        {"@context": "https://schema.org", "@type": "FAQPage",
         "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]},
        breadcrumb_ld(trail),
    ]
    return page_shell(ctx, title=title, desc=desc, path=path, og_image=abs_url(images[0]), body=body, jsonld=ld, lightbox=True)


def build_projects_index(ctx, projects, lang='en'):
    is_zh = (lang == 'zh')
    is_ms = (lang == 'ms')
    path = "/zh/xin-loupan-miri" if is_zh else ("/ms/projek-baru-miri" if is_ms else "/projects/")
    html_lang = "zh-Hans-MY" if is_zh else ("ms-MY" if is_ms else "en-MY")
    og_locale = "zh_CN" if is_zh else ("ms_MY" if is_ms else "en_MY")
    n = len(projects)

    areas_sorted = sorted({p["area"] for p in projects})
    area_opts = ''.join(
        f'<option value="{escape_html(a.lower())}">{escape_html((AREA_ZH.get(a, "") + " " + a).strip() if is_zh else a)}</option>'
        for a in areas_sorted
    )
    cats = [("landed", PROJECT_CAT_ZH["landed"] if is_zh else (PROJECT_CAT_MS["landed"] if is_ms else "Landed")),
            ("condo", PROJECT_CAT_ZH["condo"] if is_zh else (PROJECT_CAT_MS["condo"] if is_ms else "Condo & SOHO")),
            ("commercial", PROJECT_CAT_ZH["commercial"] if is_zh else (PROJECT_CAT_MS["commercial"] if is_ms else "Commercial & Shoplot")),
            ("land", PROJECT_CAT_ZH["land"] if is_zh else (PROJECT_CAT_MS["land"] if is_ms else "Land"))]
    cat_opts = ''.join(f'<option value="{k}">{escape_html(v)}</option>' for k, v in cats)

    if is_zh:
        title = f"美里新楼盘与新发展项目出售 ({n}个项目) | 排屋、半独立、公寓与店屋 | {BRAND}"
        desc = f"最新 {n} 个美里及砂拉越发展商新楼盘与商业项目：排屋、半独立、独立屋、公寓与店屋，涵盖鲁洼、史纳丁、埔奕、罗东、罗冰、机场区与绕道。联系 Jong (REN 84702) 获取户型图与最新价单。"
        h1 = f"美里与砂拉越新楼盘与新发展项目（{n} 个在售项目）"
        intro = "浏览 Kommons Realty / EXPRESS 团队目前代理的所有全新发展商项目，涵盖美里鲁洼（Luak）、史纳丁（Senadin）、埔奕（Pujut）、罗东（Lutong）、罗冰（Lopeng）、机场区（Airport）、美里绕道（Bypass）及东姑村，以及民都鲁、古晋与吉隆坡精选项目。支持按区域、类别与预算筛选，点击任意项目即可查看完整价目表或直接 WhatsApp Jong 索取户型图。"
        trail = [("首页", "/"), ("美里中文房产", "/zh/"), ("美里新楼盘", path)]
        search_ph = "🔍 搜索项目名称、区域或房型（如 Alcasa, Luak, 鲁洼, 排屋, 半独立）"
        all_cat_lbl, all_area_lbl, any_budget_lbl = "全部类别", "全部区域", "不限预算"
        sort_opts = '<option value="default">推荐排序（现房优先）</option><option value="asc">价格从低到高</option><option value="desc">价格从高到低</option><option value="ready">仅看现房优先</option>'
        tab_labels = [("all", f"全部项目 ({n})"), ("ready", "⭐ 现房 / 已完工"), ("under500", "💰 RM 50万以下"), ("semid", "🏡 半独立 / 独立屋"), ("commercial", "🏢 商业店屋"), ("outside", "🗺️ 砂拉越其他区 / 吉隆坡")]
        stat_labels = ("在售新项目", "现房 / 已完工", "RM 50万以下", "美里本地项目")
        clear_lbl = "✖ 重置筛选"
        wa_cta = "💬 WhatsApp 咨询 Jong 索取最新新楼盘价单"
        wa_msg = "你好 Jong，我想了解美里最新发展商新楼盘与优惠配套，请推荐适合我的项目！"
        faqs = [
            ("购买美里发展商新楼盘需要付中介费吗？", "通常购买发展商一手新屋由发展商直接支付代理佣金，买家无需额外支付中介费。具体优惠与律师费补贴欢迎 WhatsApp Jong (REN 84702) 确认。"),
            ("美里新发展排屋与半独立屋售价大约多少？", "目前美里单层排屋新项目从 RM 270,000 – RM 488,000 起，双层排屋多在 RM 523,000 – RM 708,000 之间，双层半独立屋常见于 RM 788,000 – RM 1,430,000。"),
            ("如何预约参观示范屋与查看户型图？", "点击任何项目的 WhatsApp 按钮或联系 +60 16-924 2000，告知您的预算与心仪区域，Jong 将为您发送官方电子手册（e-Brochure）并安排参观示范屋。"),
        ]
    elif is_ms:
        title = f"Projek Perumahan Baru di Miri & Sarawak ({n} Projek) | {BRAND}"
        desc = f"Lihat {n} projek perumahan dan komersial baru di Miri & Sarawak: rumah teres, semi-D, banglo, kondominium & shoplot di Luak, Senadin, Pujut, Lutong, Lopeng & Airport. Hubungi Jong (REN 84702)."
        h1 = f"Projek Perumahan & Komersial Baru di Miri & Sarawak ({n} Projek)"
        intro = "Terokai semua projek pemaju terkini di bawah rangkaian EXPRESS Group (Kommons Realty) merangkumi kawasan utama Miri seperti Luak, Senadin, Pujut, Lutong, Lopeng, Airport, Bypass dan Taman Tunku serta projek terpilih di Bintulu, Kuching dan Kuala Lumpur."
        trail = [("Utama", "/"), ("Hartanah Miri (BM)", "/ms/"), ("Projek Baru", path)]
        search_ph = "🔍 Cari nama projek, kawasan atau jenis rumah..."
        all_cat_lbl, all_area_lbl, any_budget_lbl = "Semua Kategori", "Semua Kawasan", "Semua Bajet"
        sort_opts = '<option value="default">Susunan Pilihan Jong</option><option value="asc">Harga Terendah</option><option value="desc">Harga Tertinggi</option><option value="ready">Siap Dibina Dahulu</option>'
        tab_labels = [("all", f"Semua ({n})"), ("ready", "⭐ Siap Dibina"), ("under500", "💰 Bawah RM 500k"), ("semid", "🏡 Semi-D & Banglo"), ("commercial", "🏢 Komersial"), ("outside", "🗺️ Luar Miri")]
        stat_labels = ("Jumlah Projek", "Siap Dibina", "Bawah RM 500k", "Projek di Miri")
        clear_lbl = "✖ Set Semula"
        wa_cta = "💬 Hubungi Jong di WhatsApp untuk Pelan Lantai & Harga Terkini"
        wa_msg = "Hai Jong, saya berminat dengan projek perumahan baru di Miri. Boleh kongsikan pilihan ikut bajet saya?"
        faqs = [
            ("Berapakah harga projek rumah baru di Miri?", "Rumah teres setingkat bermula dari RM 270,000 hingga RM 488,000, rumah teres dua tingkat sekitar RM 523,000 hingga RM 708,000, dan rumah semi-D dua tingkat dari RM 788,000 ke atas."),
            ("Bagaimana cara mendapatkan e-brosur dan semakan kelayakan pinjaman?", "Klik butang WhatsApp pada mana-mana projek atau hubungi Jong (REN 84702, Kommons Realty) di +60 16-924 2000 untuk pelan lantai, pakej pemaju dan temujanji rumah contoh."),
        ]
    else:
        title = f"New Housing & Commercial Projects in Miri, Sarawak ({n} Launches) | {BRAND}"
        desc = f"Explore {n} active developer projects in Miri & Sarawak: new terrace houses, semi-detached homes, condos, shoplots & land in Luak, Senadin, Pujut, Lutong, Lopeng & Airport. Book with Jong (REN 84702)."
        h1 = f"New Developer Projects in Miri & Sarawak ({n} Active Launches)"
        intro = "Browse all active developer launches marketed by EXPRESS Group (Kommons Realty) across Miri — including Luak, Senadin, Pujut, Lutong, Lopeng, Airport, Bypass, Taman Tunku, and Tudan — plus selected developments in Bekenu, Bintulu, Kuching, Kota Samarahan, and Kuala Lumpur. Filter by area, category, or budget below, and WhatsApp Jong (REN 84702) for official floor plans and viewing appointments."
        trail = [("Home", "/"), ("New Projects", path)]
        search_ph = "🔍 Search project name, area or unit type (e.g. Alcasa, Luak, Terrace, Semi-D, Shoplot)..."
        all_cat_lbl, all_area_lbl, any_budget_lbl = "All Categories", "All Areas", "Any Budget"
        sort_opts = '<option value="default">Jong&rsquo;s Recommended Order</option><option value="asc">Lowest Price First</option><option value="desc">Highest Price First</option><option value="ready">Ready / Completed First</option>'
        tab_labels = [("all", f"All Launches ({n})"), ("ready", "⭐ Ready / Completed"), ("under500", "💰 Under RM 500k"), ("semid", "🏡 Semi-D & Bungalows"), ("commercial", "🏢 Commercial"), ("outside", "🗺️ Outside Miri")]
        stat_labels = ("Curated Launches", "Ready to View", "Under RM 500k", "Miri Launches")
        clear_lbl = "✖ Reset"
        wa_cta = "💬 WhatsApp Jong for Floor Plans & Developer Packages (+60 16-924 2000)"
        wa_msg = "Hi Jong, I'm browsing your New Developer Projects directory and would like recommendations based on my budget."
        faqs = [
            ("How much do new developer houses cost in Miri, Sarawak?",
             "New single-storey terrace launches in Miri start from around RM 270,000 to RM 488,000, double-storey terraces typically start from RM 523,000 to RM 708,000, and new double-storey semi-detached homes commonly range from RM 788,000 to RM 1,430,000."),
            ("Can Jong help with e-brochures, show-unit viewings, and bank loans?",
             "Yes. Jong Kiat Shan (REN 84702, Kommons Realty) provides official developer floor plans, latest lot availability, show-unit appointments, and bank loan eligibility checks for all projects listed here."),
            ("Are prices and completion dates guaranteed?",
             "All prices and estimated completion dates are indicative based on current developer releases and subject to change. WhatsApp Jong at +60 16-924 2000 for live unit availability and current developer packages."),
        ]

    cards = ''.join(project_card_html(p, lang=lang) for p in projects)
    faq_html = ''.join(f'<div class="faq-box"><h3>{escape_html(q)}</h3><p>{escape_html(a)}</p></div>' for q, a in faqs)
    lang_chips = (
        '<a href="/projects/">English (All 81 Projects)</a>'
        '<a href="/zh/xin-loupan-miri">中文版 (美里新楼盘)</a>'
        '<a href="/ms/projek-baru-miri">Bahasa Malaysia (Projek Baru)</a>'
        '<a href="/miri-property-price-guide">Miri Price Guide</a>'
    )

    ready_cnt = sum(1 for p in projects if p.get("ready"))
    u500_cnt = sum(1 for p in projects if p.get("min_price") and p["min_price"] <= 500_000)
    miri_cnt = sum(1 for p in projects if p.get("miri", True))
    tabs_html = ''.join(
        f'<button type="button" class="proj-tab{" active" if k == "all" else ""}" data-tab="{k}">{escape_html(lbl)}</button>'
        for k, lbl in tab_labels
    )

    body = f"""  <main class="seo-main">
    {breadcrumb_html(trail)}
    <h1>{escape_html(h1)}</h1>
    <p>{escape_html(intro)}</p>
    <div class="stats-row">
      <div class="stat-box"><strong>{n}</strong><span>{stat_labels[0]}</span></div>
      <div class="stat-box"><strong>{ready_cnt}</strong><span>{stat_labels[1]}</span></div>
      <div class="stat-box"><strong>{u500_cnt}</strong><span>{stat_labels[2]}</span></div>
      <div class="stat-box"><strong>{miri_cnt}</strong><span>{stat_labels[3]}</span></div>
    </div>
    <div class="chip-row">{lang_chips}</div>

    <div class="proj-tabs" id="proj-tabs">{tabs_html}</div>

    <div class="proj-filter-bar" id="proj-filter-bar">
      <input type="text" id="proj-search" class="proj-input" placeholder="{escape_html(search_ph)}" aria-label="Search projects" />
      <div class="proj-filter-row">
        <select id="proj-cat" class="proj-select" aria-label="Category"><option value="all">{all_cat_lbl}</option>{cat_opts}</select>
        <select id="proj-area" class="proj-select" aria-label="Area"><option value="all">{all_area_lbl}</option>{area_opts}</select>
        <select id="proj-budget" class="proj-select" aria-label="Budget">
          <option value="all">{any_budget_lbl}</option>
          <option value="400000">Up to RM 400k</option>
          <option value="500000">Up to RM 500k</option>
          <option value="600000">Up to RM 600k</option>
          <option value="700000">Up to RM 700k</option>
          <option value="900000">Up to RM 900k</option>
          <option value="1200000">Up to RM 1.2M</option>
          <option value="2000000">Up to RM 2M</option>
        </select>
        <select id="proj-sort" class="proj-select" aria-label="Sort">{sort_opts}</select>
        <button type="button" id="proj-clear" class="proj-clear-btn">{clear_lbl}</button>
      </div>
      <div class="proj-count" id="proj-count">Showing <strong>{n}</strong> of <strong>{n}</strong> projects</div>
    </div>

    <div class="card-grid proj-grid" id="proj-grid">{cards}</div>
    <p id="proj-empty" style="display:none; text-align:center; padding:32px 16px; color:#4a5568; font-weight:600;">No matching projects found. Try adjusting your filters or WhatsApp Jong for more options.</p>

    <div class="cta-row">
      <a class="wa-btn" href="https://wa.me/{PHONE_INTL}?text={urllib.parse.quote(wa_msg)}" target="_blank" rel="noopener">{wa_cta}</a>
      <a class="back-btn" href="/property/">Browse Sub-Sale &amp; Rental Listings</a>
    </div>

    <h2>{"常见问题" if is_zh else ("Soalan Lazim" if is_ms else "Frequently Asked Questions")}</h2>
    <div class="faq-list">{faq_html}</div>
  </main>
  <script>
    (function () {{
      var grid = document.getElementById('proj-grid');
      if (!grid) return;
      var cards = Array.prototype.slice.call(grid.querySelectorAll('.project-card'));
      cards.forEach(function (c, i) {{ c.dataset.orig = String(i); }});
      var qEl = document.getElementById('proj-search');
      var catEl = document.getElementById('proj-cat');
      var areaEl = document.getElementById('proj-area');
      var budEl = document.getElementById('proj-budget');
      var sortEl = document.getElementById('proj-sort');
      var clearEl = document.getElementById('proj-clear');
      var countEl = document.getElementById('proj-count');
      var emptyEl = document.getElementById('proj-empty');
      var tabBtns = Array.prototype.slice.call(document.querySelectorAll('.proj-tab'));
      var activeTab = 'all';

      function apply() {{
        var q = (qEl.value || '').toLowerCase().trim();
        var cat = catEl.value;
        var area = areaEl.value;
        var bud = budEl.value === 'all' ? Infinity : Number(budEl.value);
        var mode = sortEl.value;

        var sorted = cards.slice().sort(function (a, b) {{
          if (mode === 'asc') return Number(a.dataset.price) - Number(b.dataset.price);
          if (mode === 'desc') return Number(b.dataset.price) - Number(a.dataset.price);
          if (mode === 'ready') return (Number(b.dataset.ready) - Number(a.dataset.ready)) || (Number(a.dataset.orig) - Number(b.dataset.orig));
          return Number(a.dataset.orig) - Number(b.dataset.orig);
        }});
        var shown = 0;
        sorted.forEach(function (card) {{
          var okTab = true;
          if (activeTab === 'ready') okTab = card.dataset.ready === '1';
          else if (activeTab === 'under500') okTab = Number(card.dataset.price) <= 500000;
          else if (activeTab === 'semid') okTab = card.dataset.semid === '1';
          else if (activeTab === 'commercial') okTab = card.dataset.cat === 'commercial';
          else if (activeTab === 'outside') okTab = card.dataset.miri === '0';

          var okCat = cat === 'all' || card.dataset.cat === cat;
          var okArea = area === 'all' || card.dataset.area === area;
          var okBud = Number(card.dataset.price) <= bud;
          var okQ = !q || (card.dataset.search || '').indexOf(q) !== -1;
          var vis = okTab && okCat && okArea && okBud && okQ;
          card.style.display = vis ? '' : 'none';
          if (vis) shown++;
          grid.appendChild(card);
        }});
        countEl.innerHTML = 'Showing <strong>' + shown + '</strong> of <strong>' + cards.length + '</strong> projects';
        emptyEl.style.display = shown === 0 ? 'block' : 'none';
      }}

      tabBtns.forEach(function (btn) {{
        btn.addEventListener('click', function () {{
          activeTab = btn.dataset.tab || 'all';
          tabBtns.forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
          apply();
        }});
      }});
      [qEl, catEl, areaEl, budEl, sortEl].forEach(function (el) {{
        el.addEventListener(el === qEl ? 'input' : 'change', apply);
      }});
      clearEl.addEventListener('click', function () {{
        activeTab = 'all';
        tabBtns.forEach(function (b) {{ b.classList.toggle('active', b.dataset.tab === 'all'); }});
        qEl.value = ''; catEl.value = 'all'; areaEl.value = 'all'; budEl.value = 'all'; sortEl.value = 'default';
        apply();
      }});
    }})();
  </script>"""

    ld = [
        clean_ld({"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "description": desc,
                  "url": SITE + path, "inLanguage": html_lang, "about": {"@type": "Place", "name": "Miri, Sarawak, Malaysia"}}),
        {"@context": "https://schema.org", "@type": "ItemList", "numberOfItems": n,
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}/projects/{p['slug']}", "name": p["name"]}
                             for i, p in enumerate(projects)]},
        {"@context": "https://schema.org", "@type": "FAQPage",
         "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]},
        breadcrumb_ld(trail),
    ]
    alts = {"en-MY": "/projects/", "zh-Hans-MY": "/zh/xin-loupan-miri", "ms-MY": "/ms/projek-baru-miri", "x-default": "/projects/"}
    og = abs_url(projects[0]["image"]) if projects else LOGO
    return page_shell(ctx, title=title, desc=desc, path=path, og_image=og, body=body, jsonld=ld,
                      lang=html_lang, og_locale=og_locale, header_lang=lang, alternates=alts)


def static_home_block(ctx, listings, projects=()):
    a_chips, t_chips = other_links_chips(ctx)
    items = ''.join(
        f'<li><a href="{l["url"]}">{escape_html(l["title"])}</a> — {escape_html(l["price_text"])} ({"for rent" if l["status"] == "rent" else "sold" if l["status"] == "sold" else "for sale"}, {escape_html(l["area_label"])})</li>'
        for l in sorted(listings, key=lambda l: l["title"]))
    proj_cta = f'<a href="/projects/" class="directory-cta directory-cta-gold">Explore {len(projects)} New Developer Projects &rarr;</a>' if projects else ''
    return f"""<section class="home-static-index" id="miri-property-index">
        <h2>Miri Property for Sale and Rent: Browse by Area and Type</h2>
        <p>Looking for a house for sale in Miri, a house to rent, a shoplot, or a new developer launch? Browse our verified listings by property type or neighbourhood, or explore our full directories.</p>
        <h3>Property types</h3><div class="chip-row"><a href="/projects/">New Developer Projects ({len(projects)})</a>{t_chips}</div>
        <h3>Miri areas</h3><div class="chip-row">{a_chips}</div>
        <h3>中文 / Bahasa Malaysia</h3>
        <div class="chip-row">
            <a href="/zh/">美里房地产总览</a>
            <a href="/zh/xin-loupan-miri">美里新楼盘 ({len(projects)})</a>
            <a href="/zh/dianwu-chushou-miri">美里店屋出售</a>
            <a href="/zh/dianwu-chuzu-miri">美里店屋出租</a>
            <a href="/zh/fangzi-chushou-miri">美里房子出售</a>
            <a href="/zh/fangzi-chuzu-miri">美里房子出租</a>
            <a href="/zh/tudi-chushou-miri">美里土地出售</a>
            <a href="/zh/cangku-gongchang-miri">美里仓库与工厂</a>
            <a href="/ms/projek-baru-miri">Projek Baru Miri ({len(projects)})</a>
            <a href="/ms/rumah-untuk-dijual-miri">Rumah Untuk Dijual Miri</a>
            <a href="/ms/rumah-sewa-miri">Rumah Sewa Miri</a>
            <a href="/ms/kedai-untuk-dijual-sewa-miri">Kedai &amp; Shoplot Miri</a>
        </div>
        <div class="directory-actions">
            <a href="/property/" class="directory-cta">Browse All {len(listings)} Listings &rarr;</a>
            {proj_cta}
            <a href="/miri-property-price-guide" class="directory-cta directory-cta-alt">View Miri Price Guide &rarr;</a>
        </div>
        <details class="directory-toggle">
            <summary>View A&ndash;Z index of all {len(listings)} listings</summary>
            <ul class="link-columns">{items}</ul>
        </details>
    </section>"""


def redirect_stub(target):
    full = SITE + target
    return (f'<!DOCTYPE html>\n<html lang="en-MY"><head><meta charset="UTF-8"><title>Page moved | {BRAND}</title>'
            f'<meta name="robots" content="noindex, follow"><link rel="canonical" href="{full}">'
            f'<meta http-equiv="refresh" content="0; url={target}"></head>'
            f'<body><p>This page has moved to <a href="{target}">{full}</a>.</p></body></html>\n')


# ---------------------------------------------------------------- io helpers


def read_file(path):
    try:
        with open(path, 'r', encoding='utf-8', newline='') as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def write_file(path, content):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    if read_file(path) != content:
        with open(path, 'w', encoding='utf-8', newline='') as fh:
            fh.write(content)


def inject(html, name, content):
    pat = re.compile(rf'(<!--{name}-START-->).*?(<!--{name}-END-->)', re.S)
    if not pat.search(html):
        print(f"  warning: marker {name} missing in index.html")
        return html
    return pat.sub(lambda m: m.group(1) + content + m.group(2), html)


def load_rows():
    if OFFLINE:
        print("Offline mode: reading js/data.js")
        s = read_file("js/data.js")
        return json.loads(s.split('=', 1)[1].strip().rstrip(';'))
    print("Downloading latest property data from Google Sheets...")
    response = urllib.request.urlopen(CSV_URL)
    lines = [line.decode("utf-8") for line in response.readlines()]
    rows = list(csv.DictReader(lines))
    os.makedirs("js", exist_ok=True)
    write_file("js/data.js", f"window.PRELOADED_PROPERTY_DATA = {json.dumps(rows)};")
    print(f"Successfully synced {len(rows)} properties to js/data.js!")
    return rows


def previous_lastmods():
    text = read_file("sitemap.xml") or ''
    return {loc: (mod, sha) for loc, mod, sha in
            re.findall(r'<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>\s*<!-- sha:([0-9a-f]+) -->', text)}


# ---------------------------------------------------------------- main


def main():
    listings = build_listings(load_rows())
    prev = previous_lastmods()

    active = [l for l in listings if l["status"] != 'sold']
    area_groups = {a["slug"]: [l for l in active if a["slug"] in l["area_slugs"]] for a in AREAS}
    type_groups = {t["slug"]: [l for l in active if t["filter"](l)] for t in TYPES}
    for g in list(area_groups.values()) + list(type_groups.values()):
        g.sort(key=lambda l: (l["status"] != 'sale', l["title"]))
    areas_ok = [a for a in AREAS if area_groups[a["slug"]]]
    types_ok = [t for t in TYPES if type_groups[t["slug"]]]

    type_for_kind = {}
    for l in active:
        type_for_kind[(l["kind"], l["status"])] = [t["slug"] for t in TYPES if t["slug"] != "property-for-rent-miri" and t["filter"](l)]

    ctx = {"areas": areas_ok, "types": types_ok, "area_ok": {a["slug"] for a in areas_ok},
           "footer_links": footer_links_html(areas_ok, types_ok), "type_for_kind": type_for_kind}

    sitemap = []

    expected = {"index.html"}
    for l in listings:
        content = build_property_page(ctx, l, listings)
        write_file(f"property/{l['slug']}.html", content)
        expected.add(f"{l['slug']}.html")
        sitemap.append((l["url"], content))
    index_content = build_property_index(ctx, listings)
    write_file("property/index.html", index_content)
    for f in os.listdir("property"):
        if f.endswith('.html') and f not in expected:
            os.remove(os.path.join("property", f))
            print(f"  removed stale property/{f}")

    for d, items, groups, builder in (("area", AREAS, area_groups, build_area_page), ("type", TYPES, type_groups, build_type_page)):
        os.makedirs(d, exist_ok=True)
        keep = set()
        for it in items:
            grp = groups[it["slug"]]
            content = builder(ctx, it, grp)
            write_file(f"{d}/{it['slug']}.html", content)
            keep.add(f"{it['slug']}.html")
            if grp:
                sitemap.append((f"/{d}/{it['slug']}", content))
        for f in os.listdir(d):
            if f.endswith('.html') and f not in keep:
                os.remove(os.path.join(d, f))

    lang_count = 0
    projects = load_projects()
    for lang_code, page_defs in (("zh", ZH_PAGES), ("ms", MS_PAGES)):
        os.makedirs(lang_code, exist_ok=True)
        keep = set()
        for p in page_defs:
            grp = sorted([l for l in active if p["filter"](l)], key=lambda l: (l["status"] != 'sale', l["title"]))
            content = build_lang_page(ctx, p, grp, lang=lang_code)
            fname = f"{p['slug']}.html"
            write_file(f"{lang_code}/{fname}", content)
            keep.add(fname)
            if grp:
                sitemap.append((p["path"], content))
                lang_count += 1
        if projects:
            proj_lang_fname = "xin-loupan-miri.html" if lang_code == "zh" else "projek-baru-miri.html"
            proj_lang_path = f"/{lang_code}/" + proj_lang_fname[:-5]
            proj_lang_content = build_projects_index(ctx, projects, lang=lang_code)
            write_file(f"{lang_code}/{proj_lang_fname}", proj_lang_content)
            keep.add(proj_lang_fname)
            sitemap.append((proj_lang_path, proj_lang_content))
            lang_count += 1
        for f in os.listdir(lang_code):
            if f.endswith('.html') and f not in keep:
                os.remove(os.path.join(lang_code, f))

    proj_index_content = None
    if projects:
        os.makedirs("projects", exist_ok=True)
        keep_proj = {"index.html"}
        for p in projects:
            p_content = build_project_page(ctx, p, projects)
            write_file(f"projects/{p['slug']}.html", p_content)
            keep_proj.add(f"{p['slug']}.html")
            sitemap.append((f"/projects/{p['slug']}", p_content))
        proj_index_content = build_projects_index(ctx, projects, lang='en')
        write_file("projects/index.html", proj_index_content)
        for f in os.listdir("projects"):
            if f.endswith('.html') and f not in keep_proj:
                os.remove(os.path.join("projects", f))

    home = read_file("index.html")
    home = inject(home, "STATIC-LISTINGS", "\n    " + static_home_block(ctx, listings, projects) + "\n    ")
    home = inject(home, "FOOTER-LINKS", ctx["footer_links"])
    write_file("index.html", home)
    write_file("404.html", build_404_page(ctx, len(active)))
    price_guide_content = build_price_guide_page(ctx, active, area_groups, type_groups)
    write_file("miri-property-price-guide.html", price_guide_content)
    write_file("llms.txt", build_llms_txt(ctx, active, area_groups, type_groups, projects))

    # legacy duplicates: redirect stubs where a replacement exists, otherwise remove
    by_slug = {l["slug"]: l for l in listings}
    if os.path.isdir("listings"):
        for f in os.listdir("listings"):
            if not f.endswith('.html'):
                continue
            p = os.path.join("listings", f)
            slug = slugify(f[:-5])
            if slug in by_slug:
                write_file(p, redirect_stub(by_slug[slug]["url"]))
            else:
                os.remove(p)
    houses_target = "/type/houses-for-sale-miri" if any(t["slug"] == "houses-for-sale-miri" for t in types_ok) else "/property/"
    legacy_pages = {"PageListing/lopeng.html": "/area/lopeng", "PageListing/permy.html": "/area/permyjaya",
                    "PageListing/pujut.html": "/area/pujut", "PageListing/riam.html": "/area/riam",
                    "PageListing/senadin.html": "/area/senadin", "PageListing/semi-detached.html": houses_target,
                    "semi-detached.html": houses_target}
    for p, target in legacy_pages.items():
        if os.path.exists(p):
            write_file(p, redirect_stub(target))

    entries = [("/", home), ("/property/", index_content), ("/miri-property-price-guide", price_guide_content)]
    if proj_index_content is not None:
        entries.append(("/projects/", proj_index_content))
    entries += sitemap
    if os.path.exists("faq.html"):
        entries.append(("/faq", read_file("faq.html")))
    if os.path.exists("privacy.html"):
        entries.append(("/privacy", read_file("privacy.html")))
    out = []
    for path, content in entries:
        loc = SITE + path
        sha = hashlib.sha1(content.encode('utf-8')).hexdigest()[:10]
        mod = prev[loc][0] if loc in prev and prev[loc][1] == sha else datetime.now(timezone.utc).strftime("%Y-%m-%d")
        out.append(f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{mod}</lastmod> <!-- sha:{sha} -->\n  </url>")
    write_file("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(out) + "\n</urlset>\n")

    robots = read_file("robots.txt") or "User-agent: *\nAllow: /\n"
    if f"Sitemap: {SITE}/sitemap.xml" not in robots:
        write_file("robots.txt", robots.rstrip('\n') + f"\n\nSitemap: {SITE}/sitemap.xml\n")

    print(f"Generated {len(listings)} property pages, {len(projects)} project pages, {len(areas_ok)} area pages, {len(types_ok)} type pages, {lang_count} multilingual pages; sitemap has {len(out)} URLs.")


if __name__ == "__main__":
    main()
