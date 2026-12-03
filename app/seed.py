"""Optional demo data so a fresh install is not an empty bot."""

from __future__ import annotations

import logging

from .database import Database
from .services import properties

log = logging.getLogger(__name__)

SAMPLES: list[dict] = [
    {
        "deal_type": "sale",
        "category": "apartment",
        "title": "آپارتمان ۱۲۰ متری نوساز، سعادت‌آباد",
        "description": "نوساز، کلید نخورده، نور عالی، دو خواب، پارکینگ و انباری. "
        "دسترسی سریع به بزرگراه و مترو.",
        "price": 9_500_000_000,
        "area": 120,
        "rooms": 2,
        "floor": 4,
        "total_floors": 8,
        "year_built": 1403,
        "has_parking": 1,
        "has_elevator": 1,
        "has_storage": 1,
        "has_balcony": 1,
        "city": "تهران",
        "region": "منطقه ۲",
        "neighborhood": "سعادت‌آباد",
        "approx_address": "تهران، منطقه ۲، سعادت‌آباد",
        "exact_address": "خیابان سعادت‌آباد، کوچه بهار، پلاک ۱۲، واحد ۴",
        "owner_name": "آقای رضایی",
        "owner_phone": "09121234567",
        "is_featured": 1,
    },
    {
        "deal_type": "rent",
        "category": "apartment",
        "title": "آپارتمان ۸۵ متری، منطقه ۵",
        "description": "دو خواب، آسانسور و پارکینگ، مناسب زوج جوان. "
        "قابل تبدیل ودیعه و اجاره.",
        "price": 500_000_000,
        "rent": 18_000_000,
        "area": 85,
        "rooms": 2,
        "floor": 2,
        "total_floors": 5,
        "year_built": 1398,
        "has_parking": 1,
        "has_elevator": 1,
        "has_storage": 1,
        "city": "تهران",
        "region": "منطقه ۵",
        "neighborhood": "پونک",
        "approx_address": "تهران، منطقه ۵، پونک",
        "exact_address": "بلوار پونک، خیابان گلستان، پلاک ۸، واحد ۲",
        "owner_name": "خانم کریمی",
        "owner_phone": "09351112233",
    },
    {
        "deal_type": "sale",
        "category": "villa",
        "title": "ویلا ۳۰۰ متری با استخر، لواسان",
        "description": "سند تک‌برگ، محوطه اختصاصی، استخر سرپوشیده، مناسب سکونت دائم.",
        "price": 25_000_000_000,
        "area": 220,
        "land_area": 300,
        "rooms": 3,
        "year_built": 1401,
        "has_parking": 1,
        "has_storage": 1,
        "city": "تهران",
        "region": "لواسان",
        "neighborhood": "افجه",
        "approx_address": "تهران، لواسان، محدوده افجه",
        "exact_address": "جاده لواسان، کوچه دریاچه، پلاک ۳",
        "owner_name": "آقای محمدی",
        "owner_phone": "09127778899",
        "is_featured": 1,
    },
    {
        "deal_type": "sale",
        "category": "land",
        "title": "زمین ۵۰۰ متری با مجوز ساخت",
        "description": "دو نبش، برق و آب و گاز، مجوز ساخت چهار طبقه.",
        "price": 4_000_000_000,
        "area": 500,
        "city": "تهران",
        "region": "شهریار",
        "neighborhood": "وحیدیه",
        "approx_address": "تهران، شهریار، وحیدیه",
        "exact_address": "شهریار، بلوار ولیعصر، کوچه ۱۲، پلاک ۴۵",
        "owner_name": "آقای اکبری",
        "owner_phone": "09122223344",
    },
    {
        "deal_type": "rent",
        "category": "shop",
        "title": "مغازه ۴۵ متری بر خیابان اصلی",
        "description": "موقعیت تجاری عالی، ویترین شیشه‌ای، مناسب کافه یا فروشگاه.",
        "price": 1_200_000_000,
        "rent": 40_000_000,
        "area": 45,
        "floor": 0,
        "city": "تهران",
        "region": "منطقه ۱۲",
        "neighborhood": "خیابان ولیعصر",
        "approx_address": "تهران، منطقه ۱۲، نزدیک مترو",
        "exact_address": "خیابان ولیعصر، نرسیده به چهارراه، پلاک ۲۲۰",
        "owner_name": "آقای تهرانی",
        "owner_phone": "09129998877",
    },
    {
        "deal_type": "presale",
        "category": "office",
        "title": "دفتر کار ۱۱۰ متری، منطقه ۶",
        "description": "پیش‌فروش با تحویل ۱۸ ماهه، سند رسمی، امکان پرداخت اقساطی.",
        "price": 12_000_000_000,
        "area": 110,
        "rooms": 2,
        "floor": 7,
        "total_floors": 12,
        "year_built": 1404,
        "has_parking": 1,
        "has_elevator": 1,
        "city": "تهران",
        "region": "منطقه ۶",
        "neighborhood": "فاطمی",
        "approx_address": "تهران، منطقه ۶، فاطمی",
        "exact_address": "خیابان فاطمی، کوچه شفق، پلاک ۹، طبقه ۷",
        "owner_name": "شرکت آرمان",
        "owner_phone": "02188889999",
    },
]


async def seed_demo(db: Database) -> int:
    if await properties.count_all(db) > 0:
        return 0
    for sample in SAMPLES:
        await properties.create(db, sample, 0)
    log.info("Seeded %s demo properties", len(SAMPLES))
    return len(SAMPLES)
