"""yemek2 fiyat/siralama mantigi, utils sehir cozumu ve API sozlesmesi testleri.

Calistirma (proje kokunden):
    python -m unittest discover -s tests -t .
"""

import unittest

import yemek2
from utils import resolve_city_slug


class TestNormalizePriceValue(unittest.TestCase):
    def setUp(self):
        yemek2._PRICE_UNIT_WARNED.clear()

    def test_minor_100e_bolunur(self):
        self.assertEqual(yemek2._normalize_price_value(4500, unit='minor'), 45.0)

    def test_major_aynen_kalir(self):
        self.assertEqual(yemek2._normalize_price_value(4500, unit='major'), 4500.0)

    def test_sifir_ve_gecersiz(self):
        self.assertEqual(yemek2._normalize_price_value(0, unit='major'), 0.0)
        self.assertEqual(yemek2._normalize_price_value(-5, unit='minor'), 0.0)
        self.assertEqual(yemek2._normalize_price_value('abc', unit='major'), 0.0)
        self.assertEqual(yemek2._normalize_price_value(None, unit='minor'), 0.0)

    def test_unit_verildiginde_uyari_yok(self):
        yemek2._normalize_price_value(5000, unit='minor', site='Getir')
        yemek2._normalize_price_value(5000, unit='major', site='Migros')
        self.assertEqual(yemek2._PRICE_UNIT_WARNED, set())

    def test_unit_yoksa_tahmin_ve_uyari(self):
        with self.assertLogs('yemek2', level='WARNING') as log:
            self.assertEqual(yemek2._normalize_price_value(5000, site='yeni'), 50.0)
        self.assertIn('price_unit eksik', log.output[0])
        self.assertIn('yeni', log.output[0])

    def test_uyari_site_basina_tek(self):
        with self.assertLogs('yemek2', level='WARNING') as log:
            for _ in range(5):
                yemek2._normalize_price_value(5000, site='yeni')
            yemek2._normalize_price_value(6000, site='baska')
        self.assertEqual(len(log.output), 2)

    def test_unit_yoksa_heuristik_sinirlari(self):
        # assertLogs beklenen uyariyi yakalar; test ciktisi temiz kalir.
        with self.assertLogs('yemek2', level='WARNING'):
            self.assertEqual(yemek2._normalize_price_value(2999), 2999.0)
            self.assertEqual(yemek2._normalize_price_value(3000), 30.0)
            self.assertEqual(yemek2._normalize_price_value(200000), 2000.0)
            self.assertEqual(yemek2._normalize_price_value(200001), 200001.0)
            self.assertEqual(yemek2._normalize_price_value(4500.5), 4500.5)


class TestNormalizeResultPrices(unittest.TestCase):
    def setUp(self):
        yemek2._PRICE_UNIT_WARNED.clear()

    def test_minor_ve_major_birlikte(self):
        rows = [
            {'site': 'Getir', 'price': 4500, 'price_unit': 'minor'},
            {'site': 'Migros', 'price': 180, 'price_unit': 'major'},
        ]
        out = yemek2._normalize_result_prices(rows)
        self.assertEqual([r['price'] for r in out], [45.0, 180.0])
        # Cikista birim her zaman major'a sabitlenir.
        self.assertEqual({r['price_unit'] for r in out}, {'major'})

    def test_gercek_indirim_korunur(self):
        out = yemek2._normalize_result_prices(
            [{'price': 100, 'discounted': 80, 'price_unit': 'major'}]
        )
        self.assertEqual(out[0]['discounted'], 80.0)

    def test_indirim_fiyattan_kucuk_degilse_sifirlanir(self):
        for discounted in (100, 120):
            out = yemek2._normalize_result_prices(
                [{'price': 100, 'discounted': discounted, 'price_unit': 'major'}]
            )
            self.assertEqual(out[0]['discounted'], 0.0)

    def test_girdi_kopyalanir_orijinal_bozulmaz(self):
        row = {'price': 4500, 'price_unit': 'minor'}
        yemek2._normalize_result_prices([row])
        self.assertEqual(row['price'], 4500)
        self.assertEqual(row['price_unit'], 'minor')


class TestEffectivePrice(unittest.TestCase):
    def setUp(self):
        yemek2._PRICE_UNIT_WARNED.clear()

    def test_indirim_varsa_indirimli_fiyat(self):
        row = {'price': 100, 'discounted': 80, 'price_unit': 'major'}
        self.assertEqual(yemek2._get_effective_price(row), 80.0)

    def test_indirim_yoksa_normal_fiyat(self):
        row = {'price': 100, 'discounted': 0, 'price_unit': 'major'}
        self.assertEqual(yemek2._get_effective_price(row), 100.0)

    def test_gorunur_fiyat_kontrolu(self):
        self.assertTrue(yemek2._has_visible_price({'price': 10, 'price_unit': 'major'}))
        self.assertFalse(yemek2._has_visible_price({'price': 0, 'price_unit': 'major'}))


class TestSortResults(unittest.TestCase):
    def setUp(self):
        yemek2._PRICE_UNIT_WARNED.clear()
        self.rows = [
            {'product_name': 'c', 'store_title': 'Z', 'price': 50, 'price_unit': 'major'},
            {'product_name': 'a', 'store_title': 'M', 'price': 10, 'price_unit': 'major'},
            {'product_name': 'b', 'store_title': 'A', 'price': 0, 'price_unit': 'major'},
        ]

    def test_fiyata_gore_artan_ve_fiyatsizlar_sonda(self):
        names = [r['product_name'] for r in yemek2.sort_results(self.rows, 'price')]
        self.assertEqual(names, ['a', 'c', 'b'])

    def test_fiyata_gore_azalan_ve_fiyatsizlar_sonda(self):
        names = [r['product_name'] for r in yemek2.sort_results(self.rows, 'price_desc')]
        self.assertEqual(names, ['c', 'a', 'b'])

    def test_magaza_ve_isim_siralamasi(self):
        by_store = [r['store_title'] for r in yemek2.sort_results(self.rows, 'store')]
        self.assertEqual(by_store, ['A', 'M', 'Z'])
        by_name = [r['product_name'] for r in yemek2.sort_results(self.rows, 'name')]
        self.assertEqual(by_name, ['a', 'b', 'c'])

    def test_bilinmeyen_anahtar_sirayi_bozmaz(self):
        self.assertEqual(yemek2.sort_results(self.rows, 'yok'), self.rows)


class TestResolveCitySlug(unittest.TestCase):
    def test_alias_ana_ile_cozulur(self):
        self.assertEqual(resolve_city_slug('Bodrum'), 'mugla')
        self.assertEqual(resolve_city_slug('Fethiye'), 'mugla')
        self.assertEqual(resolve_city_slug('Iskenderun'), 'hatay')

    def test_turkce_yazim_ve_buyuk_harf(self):
        self.assertEqual(resolve_city_slug('İstanbul'), 'istanbul')
        self.assertEqual(resolve_city_slug('  ANKARA  '), 'ankara')

    def test_alias_olmayan_aynen_doner(self):
        self.assertEqual(resolve_city_slug('izmir'), 'izmir')


class TestPruneSearchLogs(unittest.TestCase):
    """search_logs budama mantigi. Gercek dizine dokunmamak icin
    SEARCH_LOG_DIR gecici bir klasore yonlendiriliyor."""

    def setUp(self):
        import tempfile
        import utils
        from pathlib import Path

        self.utils = utils
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._orig = utils.SEARCH_LOG_DIR
        utils.SEARCH_LOG_DIR = Path(self.tmp.name)
        self.addCleanup(lambda: setattr(utils, 'SEARCH_LOG_DIR', self._orig))

    def _make(self, count):
        # Dosya adlari zaman damgasiyla baslar; sozluk sirasi = kronolojik sira.
        for i in range(count):
            (self.utils.SEARCH_LOG_DIR / f'2026081{i // 10}_{i:06d}_all_x_y.json').write_text('{}')

    def _names(self):
        return sorted(p.name for p in self.utils.SEARCH_LOG_DIR.glob('*.json'))

    def test_en_yeniler_kalir_eskiler_silinir(self):
        self._make(10)
        self.assertEqual(self.utils.prune_search_logs(keep=3), 7)
        kalan = self._names()
        self.assertEqual(len(kalan), 3)
        # Silinenler en eskiler olmali.
        self.assertEqual(kalan, sorted(kalan)[-3:])
        self.assertNotIn('20260810_000000_all_x_y.json', kalan)

    def test_limitin_altinda_hicbir_sey_silinmez(self):
        self._make(3)
        self.assertEqual(self.utils.prune_search_logs(keep=10), 0)
        self.assertEqual(len(self._names()), 3)

    def test_sifir_veya_negatif_budamayi_kapatir(self):
        self._make(5)
        self.assertEqual(self.utils.prune_search_logs(keep=0), 0)
        self.assertEqual(self.utils.prune_search_logs(keep=-1), 0)
        self.assertEqual(len(self._names()), 5)

    def test_bos_dizin_hata_vermez(self):
        self.assertEqual(self.utils.prune_search_logs(keep=5), 0)

    def test_json_disi_dosyalara_dokunmaz(self):
        self._make(5)
        (self.utils.SEARCH_LOG_DIR / 'README.txt').write_text('x')
        self.utils.prune_search_logs(keep=1)
        self.assertTrue((self.utils.SEARCH_LOG_DIR / 'README.txt').exists())


class TestApiContract(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        from yemek_mobil.app import app
        self.client = TestClient(app)

    def test_health(self):
        self.assertEqual(self.client.get('/health').json(), {'status': 'ok'})

    def test_options_platformlari_tek_kaynaktan_turetir(self):
        # Sabit liste geri gelirse yeni platform eklendiginde sessizce kaybolur.
        from yemek_mobil.service import DISABLED_PLATFORMS
        platforms = self.client.get('/options').json()['platforms']
        self.assertEqual(
            platforms,
            ['all'] + [p for p in yemek2.PLATFORM_TIMEOUT_SECONDS if p not in DISABLED_PLATFORMS],
        )
        self.assertIn('tiklagelsin', platforms)
        for p in DISABLED_PLATFORMS:
            self.assertNotIn(p, platforms)

    def test_options_sort_by_yemek2_ile_uyumlu(self):
        rows = [{'product_name': 'x', 'store_title': 'y', 'price': 1, 'price_unit': 'major'}]
        for key in self.client.get('/options').json()['sort_by']:
            # Desteklenmeyen anahtar listeye girerse burada fark edilir.
            self.assertEqual(len(yemek2.sort_results(rows, key)), 1)


class TestSearchCacheAndLimit(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        from fastapi.testclient import TestClient
        import yemek_mobil.app as app_mod
        import yemek_mobil.service as service
        service._cache.clear()
        self.app_mod = app_mod
        self.service = service
        self.calls = 0

        def fake_build(req):
            self.calls += 1
            rows = [{'product_name': req.query}] if req.query != 'bos' else []
            counts = {k: 0 for k in ('migros', 'trendyol', 'getir', 'migros_stores',
                                     'trendyol_stores', 'getir_stores')}
            counts['total'] = len(rows)
            return {'grouped': {}, 'all': rows, 'counts': counts, 'warn': '', 'raw': None}

        patcher = mock.patch.object(app_mod, 'build_payload', fake_build)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app_mod.app)

    def _search(self, query, city='Ankara'):
        return self.client.post('/search', json={'query': query, 'city': city})

    def test_ayni_arama_ikinci_kez_taranmaz(self):
        self.assertEqual(self._search('Lahmacun').status_code, 200)
        self.assertEqual(self._search('  lahmacun ').status_code, 200)
        self.assertEqual(self.calls, 1)

    def test_farkli_sehir_ayri_taranir(self):
        self._search('lahmacun', 'Ankara')
        self._search('lahmacun', 'Izmir')
        self.assertEqual(self.calls, 2)

    def test_sonucsuz_arama_onbellege_girmez(self):
        self._search('bos')
        self._search('bos')
        self.assertEqual(self.calls, 2)

    def test_suresi_dolan_kayit_yeniden_taranir(self):
        from unittest import mock
        self._search('pide')
        real = self.service.time.monotonic()
        with mock.patch.object(self.service.time, 'monotonic',
                               return_value=real + self.service.CACHE_TTL_SECONDS + 1):
            self._search('pide')
        self.assertEqual(self.calls, 2)

    def test_slot_yoksa_503(self):
        from unittest import mock
        import asyncio
        full = asyncio.Semaphore(0)
        with mock.patch.object(self.app_mod, '_search_slots', full), \
             mock.patch.object(self.app_mod, 'QUEUE_WAIT_SECONDS', 0.05):
            res = self._search('kumpir')
        self.assertEqual(res.status_code, 503)
        self.assertEqual(self.calls, 0)

    def test_onbellekteki_sonuc_slot_beklemez(self):
        from unittest import mock
        import asyncio
        self._search('dürüm')
        with mock.patch.object(self.app_mod, '_search_slots', asyncio.Semaphore(0)), \
             mock.patch.object(self.app_mod, 'QUEUE_WAIT_SECONDS', 0.05):
            res = self._search('dürüm')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.calls, 1)


if __name__ == '__main__':
    unittest.main()
