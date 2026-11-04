# Provider İzleme (Provider Watch) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Backend çalışırken 5 provider'ı periyodik olarak küçük bir kanarya aramasıyla yoklayan, bozulmayı yalnızca durum değiştiğinde konsola ve `provider_health/` altına raporlayan izleyici.

**Architecture:** Tek modül `provider_watch.py`: saf fonksiyonlar (`check_row`, `evaluate`, `advance`), kanarya kaydı (`CANARY`), asyncio tur döngüsü ve rapor yazıcısı. `yemek_mobil/app.py` FastAPI `lifespan` ile görevi başlatır ve `/search` boyunca bir "arama sürüyor" sayacı tutar. Oto-onarım yok.

**Tech Stack:** Python 3.12 (`.venv`), stdlib `unittest` + `asyncio`, FastAPI (mevcut). Yeni bağımlılık yok.

Spec: `docs/superpowers/specs/2026-11-04-provider-watch-design.md`

## Global Constraints

- Yeni bağımlılık eklenmez; yalnızca stdlib ve projede kurulu paketler.
- Tek yeni kaynak modül: `provider_watch.py` (proje kökünde, `yemek2.py` gibi). Tek yeni test dosyası: `tests/test_provider_watch.py`.
- Durumlar tam olarak `ok`, `empty`, `degraded`, `down`.
- `down`: istisna/timeout **veya** (`had_fetch_error` ve satır yok). `degraded`: satırların **%50'sinden fazlası** şema kontrolünü geçemiyor. `empty`: hata yok, satır yok. Diğer her durum `ok`.
- Şema kontrolü yalnızca `source_type == 'menu_item'` satırlarına uygulanır (eksik anahtar `menu_item` sayılır): `product_name` ve `store_title` dolu `str`, `price` sayı ve `> 0`, `price_unit ∈ {'major','minor'}`.
- `empty` tek turda alarm üretmez; art arda 2 tur `empty` → `degraded`.
- Konsola yalnızca durum geçişinde ve ilk turda yazılır. Durum bellekte tutulur, diske değil.
- Kanarya: sorgu `pizza`, şehir `istanbul`, sırayla (paralel değil), her biri `yemek2.PLATFORM_TIMEOUT_SECONDS[platform]` süresiyle sınırlı.
- Yemeksepeti kanaryası `search_dish_in_city_yemeksepeti`'yi **çağırmaz** (`_vendor_cache`'i kirletir); `_fetch_all_vendors_async` + `_apply_query_filter` kullanır.
- Zamanlama: ilk tur başlangıçtan 60 sn sonra, sonra `PROVIDER_WATCH_INTERVAL_HOURS` (varsayılan `6`). `PROVIDER_WATCH=0` görevi hiç başlatmaz.
- Çıktı dizini `provider_health/` git'e girmez. `last_report.json` her turda yazılır; `report-*.md` yalnızca geçiş olan turda yazılır, en fazla 20 tutulur.
- Kod yorumları ve konsol mesajları mevcut kod tabanı gibi ASCII Türkçe (ç/ş/ğ yok), `[watch]` öneki.
- Commit mesajı sonuna: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`

Testleri çalıştırma (proje kökünden): `.venv/Scripts/python.exe -m unittest discover -s tests -t .`

## File Structure

| Dosya | Sorumluluk |
|---|---|
| `provider_watch.py` (yeni) | Saf değerlendirme, kanarya kaydı, tur, raporlar, sayaç, döngü, lifespan |
| `tests/test_provider_watch.py` (yeni) | Hepsi ağsız birim testleri |
| `yemek_mobil/app.py` (değişir) | `lifespan=provider_watch.lifespan`; `/search` içinde `active_search()` |
| `.gitignore`, `README.md`, spec (değişir) | `provider_health/` yoksayma; kullanım/yeni provider notu; rapor dosya adı |

---

### Task 1: Saf değerlendirme mantığı

**Files:**
- Create: `provider_watch.py`
- Create: `tests/test_provider_watch.py`

**Interfaces:**
- Produces:
  - `check_row(row: dict) -> list[str]` — ihlal açıklamaları, boşsa satır geçerli.
  - `evaluate(rows: list[dict], status: dict, exc: str | None) -> tuple[str, list[str]]` — `(state, notes)`.
  - `advance(prev: dict | None, raw: str, now: str) -> tuple[dict, bool]` — `prev`/döndürülen giriş: `{'state': str, 'since': str, 'empty_streak': int}`; ikinci değer "geçiş oldu mu".

- [ ] **Step 1: Testleri yaz**

`tests/test_provider_watch.py`:

```python
"""provider_watch icin ag kullanmayan birim testler.

Calistirma (proje kokunden):
    python -m unittest tests.test_provider_watch
"""

import unittest

import provider_watch

GOOD = {
    'product_name': 'Pizza',
    'store_title': 'Magaza',
    'price': 100.0,
    'price_unit': 'major',
    'source_type': 'menu_item',
}


def bad(**overrides):
    return {**GOOD, **overrides}


class TestCheckRow(unittest.TestCase):
    def test_gecerli_satir_ihlal_uretmez(self):
        self.assertEqual(provider_watch.check_row(GOOD), [])

    def test_bos_isim_ve_magaza(self):
        problems = provider_watch.check_row(bad(product_name='  ', store_title=None))
        self.assertIn('product_name bos', problems)
        self.assertIn('store_title bos', problems)

    def test_fiyat_gecersiz_degerler(self):
        for price in (0, -5, None, '10', True):
            problems = provider_watch.check_row(bad(price=price))
            self.assertTrue(any(p.startswith('price gecersiz') for p in problems), price)

    def test_int_fiyat_gecerli(self):
        self.assertEqual(provider_watch.check_row(bad(price=7599, price_unit='minor')), [])

    def test_price_unit_gecersiz(self):
        problems = provider_watch.check_row(bad(price_unit='x'))
        self.assertTrue(any(p.startswith('price_unit gecersiz') for p in problems))


class TestEvaluate(unittest.TestCase):
    OK_STATUS = {'had_fetch_error': False}
    ERR_STATUS = {'had_fetch_error': True}

    def test_istisna_down(self):
        self.assertEqual(provider_watch.evaluate([GOOD], self.OK_STATUS, 'timeout')[0], 'down')

    def test_hata_ve_bos_down(self):
        self.assertEqual(provider_watch.evaluate([], self.ERR_STATUS, None)[0], 'down')

    def test_hatasiz_bos_empty(self):
        self.assertEqual(provider_watch.evaluate([], self.OK_STATUS, None)[0], 'empty')

    def test_saglikli_ok_notsuz(self):
        self.assertEqual(provider_watch.evaluate([GOOD] * 3, self.OK_STATUS, None), ('ok', []))

    def test_hata_ama_satir_dolu_ok_ve_not(self):
        state, notes = provider_watch.evaluate([GOOD], self.ERR_STATUS, None)
        self.assertEqual(state, 'ok')
        self.assertTrue(any('kismi' in n for n in notes))

    def test_yariyi_asan_ihlal_degraded(self):
        rows = [bad(price=0)] * 3 + [GOOD]
        state, notes = provider_watch.evaluate(rows, self.OK_STATUS, None)
        self.assertEqual(state, 'degraded')
        self.assertIn('3/4 satir sema ihlali', notes)
        self.assertLessEqual(len(notes), 4)  # ozet + en fazla 3 ornek

    def test_tam_yari_ihlal_ok_ama_not_dusulur(self):
        rows = [bad(price=0)] * 2 + [GOOD] * 2
        state, notes = provider_watch.evaluate(rows, self.OK_STATUS, None)
        self.assertEqual(state, 'ok')
        self.assertTrue(any('sema' in n for n in notes))

    def test_menu_disi_satirlar_fiyat_kontrolune_girmez(self):
        # Trendyol restoran fallback satirlari urun fiyati tasimaz.
        rows = [bad(price=0, source_type='restaurant_fallback')] * 5
        self.assertEqual(provider_watch.evaluate(rows, self.OK_STATUS, None), ('ok', []))


class TestAdvance(unittest.TestCase):
    def test_ilk_tur_mevcut_durum_raporlanir(self):
        for raw in ('ok', 'down', 'empty'):
            entry, changed = provider_watch.advance(None, raw, 't0')
            self.assertTrue(changed)
            self.assertEqual(entry['state'], raw)
            self.assertEqual(entry['since'], 't0')

    def test_ayni_durum_sessiz_ve_since_korunur(self):
        prev, _ = provider_watch.advance(None, 'ok', 't0')
        entry, changed = provider_watch.advance(prev, 'ok', 't1')
        self.assertFalse(changed)
        self.assertEqual(entry['since'], 't0')

    def test_gecis_raporlanir_ve_since_yenilenir(self):
        prev, _ = provider_watch.advance(None, 'ok', 't0')
        entry, changed = provider_watch.advance(prev, 'down', 't1')
        self.assertTrue(changed)
        self.assertEqual((entry['state'], entry['since']), ('down', 't1'))

    def test_tek_tur_empty_alarm_degil(self):
        prev, _ = provider_watch.advance(None, 'ok', 't0')
        entry, changed = provider_watch.advance(prev, 'empty', 't1')
        self.assertFalse(changed)
        self.assertEqual(entry['state'], 'ok')
        self.assertEqual(entry['empty_streak'], 1)

    def test_iki_tur_art_arda_empty_degraded(self):
        prev, _ = provider_watch.advance(None, 'ok', 't0')
        prev, _ = provider_watch.advance(prev, 'empty', 't1')
        entry, changed = provider_watch.advance(prev, 'empty', 't2')
        self.assertTrue(changed)
        self.assertEqual(entry['state'], 'degraded')

    def test_empty_serisi_ok_ile_sifirlanir(self):
        prev, _ = provider_watch.advance(None, 'ok', 't0')
        prev, _ = provider_watch.advance(prev, 'empty', 't1')
        prev, _ = provider_watch.advance(prev, 'ok', 't2')
        self.assertEqual(prev['empty_streak'], 0)
        entry, changed = provider_watch.advance(prev, 'empty', 't3')
        self.assertFalse(changed)  # seri yeniden 1'den baslar


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: `ModuleNotFoundError: No module named 'provider_watch'`

- [ ] **Step 3: Minimum uygulamayı yaz**

`provider_watch.py`:

```python
"""Provider izleme: backend calisirken provider saglik yoklamasi.

Tasarim: docs/superpowers/specs/2026-11-04-provider-watch-design.md
Her provider icin kucuk bir kanarya aramasi calistirilir; sonuc ok / empty /
degraded / down olarak siniflanir ve yalnizca durum degisince raporlanir.
Oto-onarim yok: yalnizca tespit ve rapor.
"""

_UNITS = ('major', 'minor')


def check_row(row):
    """Normalize bir sonuc satirinin uygulamanin tukettigi sozlesmeyi
    karsilayip karsilamadigini kontrol eder. Ihlal aciklamalari dondurur."""
    problems = []
    for key in ('product_name', 'store_title'):
        value = row.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f'{key} bos')
    price = row.get('price')
    if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
        problems.append(f'price gecersiz ({price!r})')
    if row.get('price_unit') not in _UNITS:
        problems.append(f"price_unit gecersiz ({row.get('price_unit')!r})")
    return problems


def evaluate(rows, status, exc):
    """Bir kanarya sonucunu (state, notes) olarak siniflar."""
    if exc:
        return 'down', []
    if not rows:
        return ('down' if status.get('had_fetch_error') else 'empty'), []

    notes = []
    if status.get('had_fetch_error'):
        notes.append('kismi fetch hatasi (satirlar geldi)')
    # Restoran-duzeyi fallback satirlari (orn. Trendyol) urun fiyati tasimaz.
    menu_rows = [r for r in rows if r.get('source_type', 'menu_item') == 'menu_item']
    bad = [(r, p) for r in menu_rows if (p := check_row(r))]
    if bad:
        notes.append(f'{len(bad)}/{len(menu_rows)} satir sema ihlali')
        notes.extend(f"{r.get('product_name')!r}: {', '.join(p)}" for r, p in bad[:3])
    if len(bad) * 2 > len(menu_rows):
        return 'degraded', notes
    return 'ok', notes


def advance(prev, raw, now):
    """Onceki giris ve yeni ham durumdan (yeni_giris, gecis_oldu_mu) uretir.

    prev None ise ilk turdur: mevcut durum raporlanir. Tek tur 'empty'
    onceki durumu korur (alarm degil); art arda 2 tur 'empty' 'degraded' olur."""
    streak = (prev['empty_streak'] if prev else 0) + 1 if raw == 'empty' else 0
    if raw == 'empty' and prev and streak < 2:
        state = prev['state']
    elif raw == 'empty' and streak >= 2:
        state = 'degraded'
    else:
        state = raw
    changed = prev is None or state != prev['state']
    since = now if changed else prev['since']
    return {'state': state, 'since': since, 'empty_streak': streak}, changed
```

- [ ] **Step 4: Testlerin geçtiğini doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: `OK` (21 test)

- [ ] **Step 5: Commit**

```bash
git add provider_watch.py tests/test_provider_watch.py
git commit -m "feat: provider izleme saf degerlendirme mantigi (check_row, evaluate, advance)"
```

(Commit mesajının sonuna Global Constraints'teki `Co-Authored-By` satırını ekle.)

---

### Task 2: Kanaryalar, tur, raporlar ve arama sayacı

**Files:**
- Modify: `provider_watch.py` (import bloğu + dosyanın sonuna ekleme)
- Modify: `tests/test_provider_watch.py` (import bloğu + sonuna sınıflar)

**Interfaces:**
- Consumes: `evaluate`, `advance` (Task 1).
- Produces:
  - `CANARY: dict[str, {'run': Callable[[], list[dict]], 'status': Callable[[], dict]}]`
  - `REPORT_DIR: Path`, `KEEP_REPORTS: int`, `BUSY_RETRY_SECONDS: float`
  - `_state: dict[str, dict]`, `_active: {'n': int}`
  - `active_search()` — sayaç artıran/azaltan bağlam yöneticisi
  - `async _wait_idle() -> None`
  - `async _probe(name: str) -> {'rows','status','exc','seconds'}`
  - `async run_round() -> dict[str, dict]` — provider başına `{'state','since','rows','seconds','status','exc','notes'}`
  - `_write_reports(results, transitions, now)`, `_rotate()`

- [ ] **Step 1: Testleri yaz**

`tests/test_provider_watch.py` import bloğunu şu hale getir:

```python
import asyncio
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import provider_watch
```

Dosyanın sonundaki `if __name__ == '__main__':` bloğundan **önce** ekle:

```python
def fake_canary(rows=None, status=None, exc=None):
    """CANARY girisi: run() rows dondurur veya exc firlatir."""
    def run():
        if exc:
            raise exc
        return list(rows if rows is not None else [GOOD])
    return {'run': run, 'status': lambda: dict(status or {'had_fetch_error': False})}


class TestRunRound(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.report_dir = Path(tmp.name) / 'provider_health'
        patcher = mock.patch.object(provider_watch, 'REPORT_DIR', self.report_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        provider_watch._state.clear()
        self.addCleanup(provider_watch._state.clear)

    async def round(self, canaries):
        out = io.StringIO()
        with mock.patch.dict(provider_watch.CANARY, canaries, clear=True), \
             contextlib.redirect_stdout(out):
            results = await provider_watch.run_round()
        return results, out.getvalue()

    async def test_istisna_diger_providerlari_engellemez(self):
        results, _ = await self.round({
            'a': fake_canary(exc=RuntimeError('boom')),
            'b': fake_canary(),
        })
        self.assertEqual(results['a']['state'], 'down')
        self.assertIn('RuntimeError: boom', results['a']['exc'])
        self.assertEqual(results['b']['state'], 'ok')
        saved = (self.report_dir / 'last_report.json').read_text(encoding='utf-8')
        self.assertIn('"a"', saved)
        self.assertIn('"b"', saved)

    async def test_ilk_tur_raporlanir_ve_markdown_yazilir(self):
        _, out = await self.round({'a': fake_canary(), 'b': fake_canary(exc=RuntimeError('x'))})
        self.assertIn('[watch] SAGLIKLI a: ilk tur -> ok', out)
        self.assertIn('[watch] KIRILDI b: ilk tur -> down', out)
        self.assertEqual(len(list(self.report_dir.glob('report-*.md'))), 1)

    async def test_ayni_durum_sessiz_ve_yeni_markdown_yok(self):
        canaries = {'a': fake_canary()}
        await self.round(canaries)
        _, out = await self.round(canaries)
        self.assertEqual(out, '')
        self.assertEqual(len(list(self.report_dir.glob('report-*.md'))), 1)

    async def test_gecis_raporlanir(self):
        await self.round({'a': fake_canary()})
        _, out = await self.round({'a': fake_canary(exc=RuntimeError('boom'))})
        self.assertIn('[watch] KIRILDI a: ok -> down', out)
        report = max(self.report_dir.glob('report-*.md')).read_text(encoding='utf-8')
        self.assertIn('a: ok -> down', report)

    async def test_duzelme_raporlanir(self):
        await self.round({'a': fake_canary(exc=RuntimeError('boom'))})
        _, out = await self.round({'a': fake_canary()})
        self.assertIn('[watch] DUZELDI a: down -> ok', out)

    async def test_timeout_down_olur(self):
        import time
        slow = {'run': lambda: time.sleep(0.5) or [GOOD], 'status': lambda: {'had_fetch_error': False}}
        with mock.patch.dict(provider_watch.PLATFORM_TIMEOUT_SECONDS, {'slow': 0.05}):
            results, _ = await self.round({'slow': slow})
        self.assertEqual(results['slow']['state'], 'down')
        self.assertEqual(results['slow']['exc'], 'timeout')

    async def test_rapor_dizini_yazilamazsa_izleme_surer(self):
        blocker = self.report_dir.parent / 'afile'
        blocker.write_text('x', encoding='utf-8')
        with mock.patch.object(provider_watch, 'REPORT_DIR', blocker / 'sub'):
            results, out = await self.round({'a': fake_canary()})
        self.assertEqual(results['a']['state'], 'ok')
        self.assertIn('rapor yazilamadi', out)

    async def test_arama_surerken_tur_bekler(self):
        order = []

        async def release():
            await asyncio.sleep(0.05)
            order.append('release')
            provider_watch._active['n'] = 0

        provider_watch._active['n'] = 1
        self.addCleanup(provider_watch._active.update, n=0)
        with mock.patch.object(provider_watch, 'BUSY_RETRY_SECONDS', 0.01):
            task = asyncio.create_task(release())
            await provider_watch._wait_idle()
            order.append('idle')
            await task
        self.assertEqual(order, ['release', 'idle'])


class TestRotateAndCounter(unittest.TestCase):
    def test_rotasyon_son_yirmiyi_tutar(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for i in range(25):
                (directory / f'report-20260101-0000{i:02d}.md').write_text('x', encoding='utf-8')
            with mock.patch.object(provider_watch, 'REPORT_DIR', directory):
                provider_watch._rotate()
            left = sorted(p.name for p in directory.glob('report-*.md'))
            self.assertEqual(len(left), 20)
            self.assertEqual(left[0], 'report-20260101-000005.md')

    def test_active_search_sayaci_artirir_ve_istisnada_da_azaltir(self):
        self.assertEqual(provider_watch._active['n'], 0)
        with provider_watch.active_search():
            self.assertEqual(provider_watch._active['n'], 1)
        self.assertEqual(provider_watch._active['n'], 0)
        with self.assertRaises(ValueError):
            with provider_watch.active_search():
                raise ValueError('x')
        self.assertEqual(provider_watch._active['n'], 0)


class TestYemeksepetiCanary(unittest.TestCase):
    def test_kanarya_vendor_cache_yazmaz_ve_arama_fonksiyonunu_cagirmaz(self):
        from providers import yemeksepeti_provider as ys

        async def fake_fetch(pairs, city):
            return []

        before = dict(ys._vendor_cache)
        with mock.patch.object(ys, '_fetch_all_vendors_async', fake_fetch), \
             mock.patch.object(ys, 'search_dish_in_city_yemeksepeti',
                               side_effect=AssertionError('cache kirletir')):
            rows = provider_watch.CANARY['yemeksepeti']['run']()
        self.assertEqual(rows, [])
        self.assertEqual(ys._vendor_cache, before)
```

- [ ] **Step 2: Testlerin başarısız olduğunu doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: Task 1 testleri geçer; yeni testler `AttributeError: module 'provider_watch' has no attribute 'CANARY'` (veya `_state`/`REPORT_DIR`) ile hata verir.

- [ ] **Step 3: Uygulamayı yaz**

`provider_watch.py`'de docstring'ten sonra, `_UNITS = ...` satırından **önce** import bloğunu ekle:

```python
import asyncio
import contextlib
import json
import time
from datetime import datetime

from config import PROJECT_ROOT
from providers import (
    getir_provider,
    migros_provider,
    tiklagelsin_provider,
    trendyol_provider,
    yemeksepeti_provider,
)
from providers.common import normalize_text
from yemek2 import PLATFORM_TIMEOUT_SECONDS, find_trendyol_city_id

REPORT_DIR = PROJECT_ROOT / 'provider_health'
KEEP_REPORTS = 20
QUERY = 'pizza'
CITY = 'istanbul'
BUSY_RETRY_SECONDS = 60

```

Dosyanın sonuna ekle:

```python
# ---------------------------------------------------------------- kanaryalar

def _canary_migros():
    want = normalize_text(CITY)
    city = next(
        (c for c in migros_provider.get_city_list() if want in normalize_text(c.get('name', ''))),
        None,
    )
    if city is None:
        raise RuntimeError(f"Migros sehir listesinde '{CITY}' yok")
    return migros_provider.search_dish_in_city_migros_parallel(city['id'], QUERY, max_stores=20)


def _canary_trendyol():
    city_id = find_trendyol_city_id(trendyol_provider.get_trendyol_cities(), CITY)
    if not city_id:
        raise RuntimeError(f"Trendyol sehir listesinde '{CITY}' yok")
    return trendyol_provider.search_dish_in_city_trendyol(1, city_id, QUERY, max_stores=20)


def _canary_getir():
    return getir_provider.search_dish_in_city_getir(CITY, QUERY, max_stores=20)


def _canary_tiklagelsin():
    return tiklagelsin_provider.search_dish_in_city_tiklagelsin(CITY, QUERY, max_stores=15)


def _canary_yemeksepeti():
    # search_dish_in_city_yemeksepeti cagrilmaz: sonucu 2 saatlik _vendor_cache'e
    # yazip gercek aramalari kucuk orneklemle kirletirdi. Sitemap adimi da
    # atlanir; yalniz vendor API erisimi ve bot engeli yoklanir.
    yemeksepeti_provider._reset_yemeksepeti_status()
    records = asyncio.run(
        yemeksepeti_provider._fetch_all_vendors_async(
            yemeksepeti_provider._ISTANBUL_FALLBACK[:5], CITY
        )
    )
    return yemeksepeti_provider._apply_query_filter(records, QUERY)


# Yeni provider eklenince buraya satir eklenmeli (README "Yeni provider eklerken").
CANARY = {
    'migros': {'run': _canary_migros, 'status': migros_provider.get_last_migros_status},
    'trendyol': {'run': _canary_trendyol, 'status': trendyol_provider.get_last_trendyol_status},
    'getir': {'run': _canary_getir, 'status': getir_provider.get_last_getir_status},
    'tiklagelsin': {'run': _canary_tiklagelsin, 'status': tiklagelsin_provider.get_last_tiklagelsin_status},
    'yemeksepeti': {'run': _canary_yemeksepeti, 'status': yemeksepeti_provider.get_last_yemeksepeti_status},
}


# ---------------------------------------------------- canli aramayla cakisma

# ponytail: kismi onlem. _LAST_*_STATUS sozlukleri global ve her arama basinda
# sifirlaniyor; kullanici aramasi kanarya SURERKEN baslarsa birbirlerinin
# durumunu ezebilir (nadir: kanarya ~10-60 sn). Kalici cozum status'u cagri
# baglamina tasimak.
_active = {'n': 0}


@contextlib.contextmanager
def active_search():
    _active['n'] += 1
    try:
        yield
    finally:
        _active['n'] -= 1


async def _wait_idle():
    while _active['n'] > 0:
        await asyncio.sleep(BUSY_RETRY_SECONDS)


# ------------------------------------------------------------------------ tur

_state = {}


async def _probe(name):
    spec = CANARY[name]
    started = time.monotonic()
    rows, exc = [], None
    try:
        rows = await asyncio.wait_for(
            asyncio.to_thread(spec['run']), PLATFORM_TIMEOUT_SECONDS.get(name, 60)
        ) or []
    except asyncio.TimeoutError:
        exc = 'timeout'
    except Exception as e:
        exc = f'{type(e).__name__}: {e}'
    return {
        'rows': rows,
        'status': spec['status'](),
        'exc': exc,
        'seconds': round(time.monotonic() - started, 1),
    }


def _label(prev, new):
    if new == 'ok':
        return 'DUZELDI' if prev else 'SAGLIKLI'
    if new == 'empty':
        return 'BOS'
    return 'KIRILDI'


def _detail(info):
    parts = [f"{info['rows']} satir", f"{info['seconds']}s"]
    if info['exc']:
        parts.append(info['exc'])
    counters = {k: v for k, v in info['status'].items() if k != 'had_fetch_error' and v}
    if counters:
        parts.append(str(counters))
    return ', '.join(parts)


async def run_round():
    now = datetime.now().isoformat(timespec='seconds')
    results, transitions = {}, []
    for name in CANARY:
        await _wait_idle()
        probe = await _probe(name)
        raw, notes = evaluate(probe['rows'], probe['status'], probe['exc'])
        prev = _state.get(name)
        _state[name], changed = advance(prev, raw, now)
        results[name] = {
            'state': _state[name]['state'],
            'since': _state[name]['since'],
            'rows': len(probe['rows']),
            'seconds': probe['seconds'],
            'status': probe['status'],
            'exc': probe['exc'],
            'notes': notes,
        }
        if changed:
            transitions.append((name, prev['state'] if prev else None, results[name]['state']))
    for name, old, new in transitions:
        print(f"[watch] {_label(old, new)} {name}: {old or 'ilk tur'} -> {new} ({_detail(results[name])})")
    _write_reports(results, transitions, now)
    return results


# ----------------------------------------------------------------- raporlar

def _markdown(results, transitions, now):
    lines = [
        f'# Provider saglik raporu - {now}',
        '',
        'Bu raporu bir Claude oturumuna yapistirip duzeltme isteyebilirsin.',
        '',
        '## Gecisler',
    ]
    lines += [f"- {name}: {old or 'ilk tur'} -> {new}" for name, old, new in transitions]
    lines += ['', '## Provider ayrintilari']
    for name, info in results.items():
        lines += [
            '',
            f"### {name}: {info['state']} (since {info['since']})",
            f"- satir: {info['rows']}, sure: {info['seconds']}s",
        ]
        if info['exc']:
            lines.append(f"- istisna: {info['exc']}")
        lines.append(f"- status: {info['status']}")
        lines += [f'- not: {note}' for note in info['notes']]
    return '\n'.join(lines) + '\n'


def _rotate():
    reports = sorted(REPORT_DIR.glob('report-*.md'))
    for old in reports[:-KEEP_REPORTS]:
        old.unlink()


def _write_reports(results, transitions, now):
    try:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        (REPORT_DIR / 'last_report.json').write_text(
            json.dumps({'generated': now, 'providers': results}, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        if transitions:
            path = REPORT_DIR / f"report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
            path.write_text(_markdown(results, transitions, now), encoding='utf-8')
            _rotate()
            print(f'[watch] rapor: {path}')
    except OSError as e:
        print(f'[watch] rapor yazilamadi: {e}')
```

- [ ] **Step 4: Testlerin geçtiğini doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: `OK` (Task 1'in 21 testi + Task 2'nin 11 testi)

- [ ] **Step 5: Tüm paketin geçtiğini doğrula**

Run: `.venv/Scripts/python.exe -m unittest discover -s tests -t .`
Expected: `OK` (122 + yeni testler). `import provider_watch` `yemek2`'yi içe aktarır; mevcut testler etkilenmemeli.

- [ ] **Step 6: Commit**

```bash
git add provider_watch.py tests/test_provider_watch.py
git commit -m "feat: provider izleme kanaryalari, tur dongusu, raporlar ve arama sayaci"
```

(Commit mesajının sonuna `Co-Authored-By` satırını ekle.)

---

### Task 3: Döngü, lifespan ve `/search` bağlantısı

**Files:**
- Modify: `provider_watch.py` (import bloğu + sonuna ekleme)
- Modify: `yemek_mobil/app.py` (tam içerik aşağıda)
- Modify: `tests/test_provider_watch.py` (sonuna sınıflar)

**Interfaces:**
- Consumes: `run_round`, `active_search`, `_active` (Task 2).
- Produces:
  - `FIRST_RUN_DELAY_SECONDS: float` (60)
  - `enabled() -> bool`, `interval_hours() -> float`
  - `async watch_loop() -> None`
  - `lifespan(app)` — `contextlib.asynccontextmanager`

- [ ] **Step 1: Testleri yaz**

`tests/test_provider_watch.py` import bloğuna `import os` ekle (stdlib grubuna, `io`'dan sonra). Dosyanın sonundaki `if __name__ == '__main__':` bloğundan **önce** ekle:

```python
class TestConfig(unittest.TestCase):
    def test_enabled_varsayilan_acik_ve_sifir_kapatir(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('PROVIDER_WATCH', None)
            self.assertTrue(provider_watch.enabled())
        with mock.patch.dict(os.environ, {'PROVIDER_WATCH': '0'}):
            self.assertFalse(provider_watch.enabled())
        with mock.patch.dict(os.environ, {'PROVIDER_WATCH': '1'}):
            self.assertTrue(provider_watch.enabled())

    def test_interval_hours(self):
        cases = {'': 6.0, 'abc': 6.0, '0.5': 0.5, '-1': 6.0, '0': 6.0, '12': 12.0}
        for raw, expected in cases.items():
            with mock.patch.dict(os.environ, {'PROVIDER_WATCH_INTERVAL_HOURS': raw}):
                self.assertEqual(provider_watch.interval_hours(), expected, raw)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('PROVIDER_WATCH_INTERVAL_HOURS', None)
            self.assertEqual(provider_watch.interval_hours(), 6.0)


class TestWatchLoop(unittest.IsolatedAsyncioTestCase):
    async def test_tur_istisnasi_dongunun_olmesine_yol_acmaz(self):
        calls = []

        async def fake_round():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError('tur patladi')

        out = io.StringIO()
        with mock.patch.object(provider_watch, 'run_round', fake_round), \
             mock.patch.object(provider_watch, 'FIRST_RUN_DELAY_SECONDS', 0.01), \
             mock.patch.dict(os.environ, {'PROVIDER_WATCH_INTERVAL_HOURS': '0.00001'}), \
             contextlib.redirect_stdout(out):
            task = asyncio.create_task(provider_watch.watch_loop())
            await asyncio.sleep(0.3)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.assertGreaterEqual(len(calls), 2)
        self.assertIn('tur hatasi: tur patladi', out.getvalue())


class TestLifespan(unittest.IsolatedAsyncioTestCase):
    async def test_kapaliyken_gorev_baslamaz(self):
        started = []

        async def fake_loop():
            started.append(1)

        with mock.patch.object(provider_watch, 'watch_loop', fake_loop), \
             mock.patch.dict(os.environ, {'PROVIDER_WATCH': '0'}):
            async with provider_watch.lifespan(None):
                await asyncio.sleep(0.05)
        self.assertEqual(started, [])

    async def test_aciksa_gorev_baslar_ve_kapanista_iptal_edilir(self):
        events = []

        async def fake_loop():
            events.append('start')
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                events.append('cancelled')
                raise

        with mock.patch.object(provider_watch, 'watch_loop', fake_loop), \
             mock.patch.dict(os.environ, {'PROVIDER_WATCH': '1'}):
            async with provider_watch.lifespan(None):
                await asyncio.sleep(0.05)
        self.assertEqual(events, ['start', 'cancelled'])


class TestSearchEndpointCounter(unittest.TestCase):
    def test_search_arama_boyunca_sayaci_artirir_ve_hatada_da_azaltir(self):
        from fastapi.testclient import TestClient
        import yemek_mobil.app as app_module

        seen = []

        def fake_build(req):
            seen.append(provider_watch._active['n'])
            raise RuntimeError('beklenen test hatasi')

        with mock.patch.object(app_module, 'build_payload', fake_build):
            response = TestClient(app_module.app).post('/search', json={'query': 'pizza', 'city': 'istanbul'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(seen, [1])
        self.assertEqual(provider_watch._active['n'], 0)
```

- [ ] **Step 2: Testlerin başarısız olduğunu doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: yeni testler `AttributeError: ... has no attribute 'enabled'` / `'lifespan'` ile; endpoint testi `seen == [0]` ile (`AssertionError: Lists differ: [0] != [1]`) başarısız olur. Önceki testler geçer.

- [ ] **Step 3: `provider_watch.py` değişikliklerini yaz**

Import bloğuna `import os` ekle (`import json` ile `import time` arasına, alfabetik: `asyncio, contextlib, json, os, time`). `BUSY_RETRY_SECONDS = 60` satırının altına ekle:

```python
FIRST_RUN_DELAY_SECONDS = 60
```

Dosyanın sonuna ekle:

```python
# ----------------------------------------------------- dongu ve yasam dongusu

def enabled():
    return os.environ.get('PROVIDER_WATCH', '1') != '0'


def interval_hours():
    try:
        hours = float(os.environ.get('PROVIDER_WATCH_INTERVAL_HOURS', '6'))
    except ValueError:
        return 6.0
    return hours if hours > 0 else 6.0


async def watch_loop():
    await asyncio.sleep(FIRST_RUN_DELAY_SECONDS)
    while True:
        try:
            await run_round()
        except Exception as e:
            print(f'[watch] tur hatasi: {e}')
        await asyncio.sleep(interval_hours() * 3600)


@contextlib.asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(watch_loop()) if enabled() else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
```

- [ ] **Step 4: `yemek_mobil/app.py` dosyasını güncelle**

Dosyanın tam yeni içeriği:

```python
import sys
from pathlib import Path

# Proje kokunu path'e ekle
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool

import provider_watch
from yemek2 import PLATFORM_TIMEOUT_SECONDS

from .models import SearchRequest, SearchResponse
from .service import build_payload

app = FastAPI(title="Yemek API", version="0.1.0", lifespan=provider_watch.lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/options")
def options():
    return {
        "platforms": ["all"] + list(PLATFORM_TIMEOUT_SECONDS),
        "sort_by": ["price", "price_desc", "store", "name"],
    }


@app.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    try:
        with provider_watch.active_search():
            payload = await run_in_threadpool(build_payload, req)
        return payload
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {e}")
```

- [ ] **Step 5: Testlerin geçtiğini doğrula**

Run: `.venv/Scripts/python.exe -m unittest tests.test_provider_watch`
Expected: `OK`

Run: `.venv/Scripts/python.exe -m unittest discover -s tests -t .`
Expected: `OK` (mevcut `/health`, `/options` sözleşme testleri dahil)

- [ ] **Step 6: Commit**

```bash
git add provider_watch.py yemek_mobil/app.py tests/test_provider_watch.py
git commit -m "feat: provider izleme dongusu, lifespan ve /search arama sayaci"
```

(Commit mesajının sonuna `Co-Authored-By` satırını ekle.)

---

### Task 4: Dokümantasyon, yoksayma ve canlı doğrulama

**Files:**
- Modify: `.gitignore`
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-11-04-provider-watch-design.md` (rapor dosya adı)

**Interfaces:**
- Consumes: Task 1-3'ün tamamı.

- [ ] **Step 1: `.gitignore` güncelle**

`# Runtime artefacts` bloğundaki `search_logs/` satırından sonra ekle:

```
provider_health/
```

- [ ] **Step 2: Spec'i uygulamayla eşle**

İki ayrıntı uygulamada netleşti: rapor adı saniye çözünürlüklü (aynı dakikada iki tur çakışmasın) ve Trendyol'un restoran-düzeyi fallback satırları (`source_type != 'menu_item'`) ürün fiyatı taşımadığı için şema kontrolüne girmez.

```bash
.venv/Scripts/python.exe - <<'EOF'
import io
p = 'docs/superpowers/specs/2026-11-04-provider-watch-design.md'
s = io.open(p, encoding='utf-8', newline='').read()
nl = '\r\n' if '\r\n' in s else '\n'
s = s.replace('\r\n', '\n')
for old, new in (
    ('report-YYYYMMDD-HHMM.md', 'report-YYYYMMDD-HHMMSS.md'),
    ('report-20261104-1400.md', 'report-20261104-140012.md'),
    ('adlandırılırsa fiyat 0 veya isim boş çıkar ve bu kontrol yakalar.\n',
     'adlandırılırsa fiyat 0 veya isim boş çıkar ve bu kontrol yakalar.\n'
     "Kontrol yalnızca `source_type == 'menu_item'` satırlarına uygulanır;\n"
     "Trendyol'un restoran-düzeyi fallback satırları (`restaurant_fallback` vb.)\n"
     'ürün fiyatı taşımadığı için dışarıda tutulur.\n'),
):
    assert s.count(old) == 1, old
    s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='').write(s.replace('\n', nl))
EOF
git diff --stat docs/superpowers/specs/2026-11-04-provider-watch-design.md
```
Expected: 1 dosya, 5 satır eklendi/değişti. `git diff` çıktısında yeni üç satırlık paragrafın "…bu kontrol yakalar." satırının hemen altına eklendiğini kontrol et.

- [ ] **Step 3: README'ye bölüm ekle**

`## HTTP Debug` başlığından **önce** ekle:

```markdown
## Provider izleme

Backend calisirken, ilk turu baslangictan 60 sn sonra olmak uzere her 6
saatte bir bes provider'i kucuk bir kanarya aramasiyla (istanbul, `pizza`)
yoklar. Sonuc `ok`, `empty`, `degraded` veya `down` olarak siniflanir ve
yalnizca durum degisince konsola `[watch] KIRILDI ...` / `DUZELDI ...`
yazilir. Ayrinti `provider_health/` altina yazilir (`last_report.json` her
turda, `report-*.md` yalnizca gecis olan turda). Rapor, bir Claude oturumuna
yapistirilip duzeltme istenebilecek bicimdedir. Izleyici kod degistirmez.

Ortam degiskenleri:

- `PROVIDER_WATCH=0`: izleyiciyi kapatir (varsayilan acik).
- `PROVIDER_WATCH_INTERVAL_HOURS=2`: tur araligini saat olarak degistirir.

Tur basina ~70 istek (gunde ~300). Tasarim:
`docs/superpowers/specs/2026-11-04-provider-watch-design.md`.
```

"Yeni provider eklerken" listesinin sonuna (son madde `Fetch hatalari ...` bitince) ekle:

```markdown
- `provider_watch.CANARY`'ya bir satir eklenmeli (`run` kucuk bir arama
  yapar, `status` o provider'in `get_last_<platform>_status` fonksiyonudur).
  Eklenmezse izleyici yeni provider'i hic yoklamaz.
```

- [ ] **Step 4: Canlı doğrulama — tek tur**

Run (bu, gerçek ağa çıkar; ~1-2 dk sürer):
```bash
.venv/Scripts/python.exe -c "import asyncio, provider_watch as w; asyncio.run(w.run_round())"
```
Expected: ilk tur olduğu için her provider için bir `[watch] ...` satırı ve `[watch] rapor: ...` satırı. Bugünkü bilinen durumda: `getir` ve `yemeksepeti` `down`; `trendyol` `ok` (veya `empty`); `tiklagelsin` `ok` (veya `empty`); `migros` `ok` (kısmi hata notuyla olabilir).

Sonra raporu oku:
```bash
cat provider_health/last_report.json
```
Expected: 5 provider, her birinde `state`, `rows`, `seconds`, `status`, `notes`.

Bir provider beklenmedik şekilde `degraded` çıkarsa `notes` alanındaki örnek satırlara bak: gerçek bir şema sorunuysa provider'ı düzelt, `check_row` yanlış alarm üretiyorsa (ör. meşru bir `price == 0` ürünü) `check_row`/`evaluate` kuralını ve spec'i birlikte güncelle. Kuralı sessizce gevşetme.

- [ ] **Step 5: Canlı doğrulama — ikinci tur sessiz**

Aynı komutu hemen tekrar çalıştırma (state bellekte, süreç kapanınca sıfırlanır). Bunun yerine tek süreçte iki tur:
```bash
.venv/Scripts/python.exe -c "import asyncio, provider_watch as w; asyncio.run(w.run_round()); print('--- ikinci tur ---'); asyncio.run(w.run_round())"
```
Expected: `--- ikinci tur ---` satırından sonra hiç `[watch]` satırı yok (durumlar değişmedi). Not: bir provider iki tur arasında gerçekten değişirse (ör. geçici DNS) satır görünebilir; bu hata değil.

- [ ] **Step 6: Canlı doğrulama — backend açılışı**

```bash
PROVIDER_WATCH=1 .venv/Scripts/python.exe -m uvicorn yemek_mobil.app:app --host 127.0.0.1 --port 8001 &
sleep 8; curl -s http://127.0.0.1:8001/health; kill %1
```
Expected: `{"status":"ok"}`; uvicorn çıktısında `Application startup complete.`, hata/traceback yok. (60 sn dolmadan kapatıldığı için tur çalışmaz; görevin başlayıp temiz iptal edildiği test paketinde doğrulandı.)

- [ ] **Step 7: Tüm testler**

Run: `.venv/Scripts/python.exe -m unittest discover -s tests -t .`
Expected: `OK`

- [ ] **Step 8: Commit**

`provider_health/` yoksayıldığı için `git status`'ta görünmemeli; Flutter'ın yazdığı `yemek_mobil_flutter/analysis_options.yaml` ve `pubspec.lock` dosyalarını **ekleme**.

```bash
git add .gitignore README.md docs/superpowers/specs/2026-11-04-provider-watch-design.md
git commit -m "docs: provider izleme kullanimi, provider_health yoksayma ve spec dosya adi"
```

(Commit mesajının sonuna `Co-Authored-By` satırını ekle.)
