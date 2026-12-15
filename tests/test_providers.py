"""providers/common.py ve provider sarmalayicilari icin birim testler.

Calistirma (proje kokunden):
    python -m unittest discover -s tests -t .
"""

import asyncio
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from providers.common import (
    SYNONYMS,
    expand_token,
    looks_like_integer,
    matches_query,
    normalize_price_major,
    normalize_text,
    to_float,
    to_float_tr,
    tokenize_query,
)
import providers.getir_provider as getir
import providers.migros_provider as migros
import providers.tiklagelsin_provider as tiklagelsin
import providers.trendyol_provider as trendyol
import providers.yemeksepeti_provider as yemeksepeti


class TestNormalizeText(unittest.TestCase):
    def test_turkce_harfler_asciiye_iner(self):
        self.assertEqual(normalize_text('Çiğ Köfte'), 'cig kofte')
        self.assertEqual(normalize_text('Adana Kebabı'), 'adana kebabi')
        self.assertEqual(normalize_text('KEBAPÇI'), 'kebapci')
        self.assertEqual(normalize_text('Şiş Tavuk'), 'sis tavuk')
        self.assertEqual(normalize_text('Özel Menü'), 'ozel menu')

    def test_noktali_ve_noktasiz_i(self):
        # 'ı' NFKD ile ayrismaz, acik eslemeyle cozuluyor.
        self.assertEqual(normalize_text('Iıİi'), 'iiii')

    def test_bosluk_ve_bos_deger(self):
        self.assertEqual(normalize_text('  bosluk  '), 'bosluk')
        self.assertEqual(normalize_text(None), '')
        self.assertEqual(normalize_text(''), '')

    def test_idempotent(self):
        for value in ('Çiğ Köfte', 'Adana Kebabı', 'Pizza'):
            once = normalize_text(value)
            self.assertEqual(normalize_text(once), once)

    def test_tum_providerlar_ayni_fonksiyonu_paylasiyor(self):
        # Refactor'un geri alinmasina karsi koruma.
        for module in (migros, getir, trendyol, yemeksepeti):
            self.assertIs(module._normalize_text, normalize_text)


class TestToFloat(unittest.TestCase):
    def test_gecerli_degerler(self):
        self.assertEqual(to_float(12), 12.0)
        self.assertEqual(to_float('12.50'), 12.5)
        self.assertEqual(to_float(0), 0.0)

    def test_gecersiz_deger_default_doner(self):
        self.assertEqual(to_float('abc'), 0.0)
        self.assertEqual(to_float(None), 0.0)
        self.assertEqual(to_float('abc', default=-1.0), -1.0)

    def test_to_float_virgulu_cevirmez(self):
        # Binlik ayraci riskinden kacinmak icin bilincli olarak ayri.
        self.assertEqual(to_float('12,50'), 0.0)

    def test_to_float_tr_virgulu_cevirir(self):
        self.assertEqual(to_float_tr('12,50'), 12.5)
        self.assertEqual(to_float_tr('12.50'), 12.5)
        self.assertEqual(to_float_tr('abc'), 0.0)


class TestPriceNormalize(unittest.TestCase):
    def test_looks_like_integer(self):
        self.assertTrue(looks_like_integer(3000.0))
        self.assertFalse(looks_like_integer(4500.5))

    def test_kurus_araligi_100e_bolunur(self):
        self.assertEqual(normalize_price_major(3000), 30.0)
        self.assertEqual(normalize_price_major(7599), 75.99)
        self.assertEqual(normalize_price_major(200000), 2000.0)

    def test_aralik_disi_dokunulmaz(self):
        self.assertEqual(normalize_price_major(2999), 2999.0)
        self.assertEqual(normalize_price_major(200001), 200001.0)
        self.assertEqual(normalize_price_major(180), 180.0)

    def test_tam_sayi_olmayan_dokunulmaz(self):
        self.assertEqual(normalize_price_major(4500.5), 4500.5)

    def test_sifir_ve_negatif(self):
        self.assertEqual(normalize_price_major(0), 0.0)
        self.assertEqual(normalize_price_major(-5), 0.0)
        self.assertEqual(normalize_price_major('abc'), 0.0)


class TestSynonyms(unittest.TestCase):
    def test_tum_girdiler_normalize_edilmis_olmali(self):
        # Turkce yazim eklemek olu kayit uretir: tokenize_query hem sorguyu
        # hem bu degerleri normalize_text'ten geciriyor. Bu test o hatayi yakalar.
        for key, values in SYNONYMS.items():
            self.assertEqual(key, normalize_text(key), f'anahtar normalize degil: {key!r}')
            for value in values:
                self.assertEqual(value, normalize_text(value), f'deger normalize degil: {value!r}')

    def test_girdilerde_tekrar_yok(self):
        for key, values in SYNONYMS.items():
            self.assertEqual(len(values), len(set(values)), f'{key} icinde tekrar var')

    def test_expand_token_bilinmeyen_tokeni_aynen_dondurur(self):
        self.assertEqual(expand_token('pizza'), ['pizza'])
        self.assertIn('hamburger', expand_token('burger'))


class TestTokenizeQuery(unittest.TestCase):
    def test_ayirici_karakterler_bosluga_cevrilir(self):
        self.assertEqual(tokenize_query('cig-kofte', use_synonyms=False), [['cig'], ['kofte']])
        self.assertEqual(tokenize_query('tavuk_burger', use_synonyms=False), [['tavuk'], ['burger']])

    def test_min_token_len_kisa_tokenlari_atar(self):
        self.assertEqual(tokenize_query('ab cde', min_token_len=3, use_synonyms=False), [['cde']])
        self.assertEqual(tokenize_query('ab cde', min_token_len=1, use_synonyms=False), [['ab'], ['cde']])

    def test_use_synonyms_kapaliyken_genisletmez(self):
        self.assertEqual(tokenize_query('burger', use_synonyms=False), [['burger']])
        self.assertIn('hamburger', tokenize_query('burger', use_synonyms=True)[0])

    def test_bos_sorgu_bos_liste(self):
        self.assertEqual(tokenize_query(''), [])
        self.assertEqual(tokenize_query('   '), [])


class TestMatchesQuery(unittest.TestCase):
    def test_and_modu_hepsini_ister(self):
        self.assertTrue(matches_query('tavuk burger', 'Tavuk Burger Menu', mode='and'))
        self.assertFalse(matches_query('tavuk pizza', 'Tavuk Burger Menu', mode='and'))

    def test_or_modu_birini_yeterli_sayar(self):
        self.assertTrue(matches_query('tavuk pizza', 'Tavuk Burger Menu', mode='or'))
        self.assertFalse(matches_query('salata pizza', 'Tavuk Burger Menu', mode='or'))

    def test_token_kalmazsa_hepsi_eslesir(self):
        # Filtre uygulanamiyorsa eleme yapilmaz.
        self.assertTrue(matches_query('ab', 'Herhangi Bir Urun', min_token_len=3))
        self.assertTrue(matches_query('', 'Herhangi Bir Urun'))

    def test_turkce_sorgu_ascii_isimle_eslesir(self):
        self.assertTrue(matches_query('çiğköfte', 'Cigkofte Durum'))
        self.assertTrue(matches_query('ÇİĞ KÖFTE', 'Cig Kofte Porsiyon'))


class TestProviderConfigs(unittest.TestCase):
    """Her provider'in sarmalayicisi dogru ekseni kullaniyor mu."""

    def test_migros_or_kullanir(self):
        # OR: tek token yetiyor. AND olsaydi False donerdi.
        self.assertTrue(migros._matches_query('pizza kebap', 'Adana Kebap'))

    def test_getir_and_kullanir(self):
        self.assertFalse(getir._matches_query('pizza kebap', 'Adana Kebap'))
        self.assertTrue(getir._matches_query('adana kebap', 'Adana Kebap'))

    def test_trendyol_and_kullanir(self):
        self.assertFalse(trendyol._matches_query('pizza kebap', 'Adana Kebap'))

    def test_getir_ve_trendyol_3_harf_altini_atar(self):
        for module in (getir, trendyol):
            # 'ab' elenince token kalmaz, eleme yapilmaz.
            self.assertTrue(module._matches_query('ab', 'Alakasiz Urun'))

    def test_yemeksepeti_esanlamli_genisletmez(self):
        # Esanlamli acik olsaydi 'kebabi' -> 'kebap' genisler ve True donerdi.
        self.assertFalse(yemeksepeti._matches_query('kebabi', 'Kebap Durum'))
        self.assertTrue(migros._matches_query('kebabi', 'Kebap Durum'))

    def test_yemeksepeti_2_harf_alt_siniri(self):
        self.assertTrue(yemeksepeti._matches_query('a', 'Alakasiz Urun'))
        self.assertFalse(yemeksepeti._matches_query('ab', 'Alakasiz Urun'))


class TestMigrosStoreMenuFetch(unittest.TestCase):
    """_get_store_menu: sayisal store_id fallback'i kaldirildi.

    Canli testte (2026-08-16) dogrulandi: Migros'un magaza detay endpoint'i
    prettyName desenini ('xxx-st-hex') zorunlu kilar; ciplak sayisal ID
    HER ZAMAN 422 doner (govde: "prettyName: '...' ile eslesmeli"). Eski
    kod pretty basarisiz/yoksa sayisal ID ile ayni endpoint'i tekrar
    deniyordu - yapisal olarak asla basarili olamayacagi icin garantili
    ikinci bir basarisiz istek ve mukerrer hata sayimi uretiyordu."""

    def setUp(self):
        migros._reset_migros_status()
        self.addCleanup(migros._reset_migros_status)

    def test_pretty_basariliysa_tek_istek_tek_sonuc(self):
        calls = []
        original = migros.get_store_menu_by_pretty
        migros.get_store_menu_by_pretty = lambda pretty: (calls.append(pretty), {'ok': True})[1]
        try:
            result = migros._get_store_menu({'prettyNameUrl': 'foo-st-1', 'id': 999})
        finally:
            migros.get_store_menu_by_pretty = original

        self.assertEqual(result, {'ok': True})
        self.assertEqual(calls, ['foo-st-1'])  # sayisal id ile ikinci istek YOK
        self.assertFalse(migros.get_last_migros_status()['had_fetch_error'])

    def test_pretty_hata_verirse_tek_kez_isaretlenir_sayisal_denenmez(self):
        calls = []

        def boom(pretty):
            calls.append(pretty)
            raise migros.RequestException('bos govde')

        original = migros.get_store_menu_by_pretty
        migros.get_store_menu_by_pretty = boom
        try:
            result = migros._get_store_menu({'prettyNameUrl': 'foo-st-1', 'id': 999})
        finally:
            migros.get_store_menu_by_pretty = original

        self.assertEqual(result, {})
        self.assertEqual(calls, ['foo-st-1'])  # sayisal fallback denenmedi
        status = migros.get_last_migros_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['menu_fetch_failures'], 1)  # eskiden 2 olurdu

    def test_pretty_yoksa_ag_hic_kullanilmaz(self):
        original = migros.get_store_menu_by_pretty
        migros.get_store_menu_by_pretty = lambda pretty: (_ for _ in ()).throw(
            AssertionError('pretty yokken cagrilmamali')
        )
        try:
            result = migros._get_store_menu({'id': 999})
        finally:
            migros.get_store_menu_by_pretty = original

        self.assertEqual(result, {})
        status = migros.get_last_migros_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['menu_fetch_failures'], 1)


class TestGetirFetchStatus(unittest.TestCase):
    """Getir'in Migros'takine benzer hata takip mekanizmasi.

    Eskiden fetch hatalari yalnizca print() ile konsola yaziliyordu, hicbir
    yere yansimiyordu; yemek_mobil/service.py 'eksik veri olabilir' uyarisi
    Migros icin uretilebiliyordu ama Getir icin karsiligi yoktu."""

    def setUp(self):
        getir._reset_getir_status()
        self.addCleanup(getir._reset_getir_status)

    def test_reset_sifirlar(self):
        getir._mark_restaurant_list_failure()
        getir._mark_detail_failure()
        getir._reset_getir_status()
        self.assertEqual(
            getir.get_last_getir_status(),
            {'had_fetch_error': False, 'restaurant_list_failures': 0, 'detail_failures': 0},
        )

    def test_restaurant_list_hatasi_sayilir_ve_bayrak_kalkar(self):
        getir._mark_restaurant_list_failure()
        status = getir.get_last_getir_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['restaurant_list_failures'], 1)
        self.assertEqual(status['detail_failures'], 0)

    def test_detail_hatasi_ayri_sayilir(self):
        getir._mark_detail_failure()
        getir._mark_detail_failure()
        status = getir.get_last_getir_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['detail_failures'], 2)
        self.assertEqual(status['restaurant_list_failures'], 0)

    def test_hata_yoksa_bayrak_kalkmaz(self):
        self.assertFalse(getir.get_last_getir_status()['had_fetch_error'])

    def test_get_last_getir_status_kopya_dondurur(self):
        # Cagiran dondurulen sozlugu degistirse ic durumu bozmamali.
        status = getir.get_last_getir_status()
        status['had_fetch_error'] = True
        status['restaurant_list_failures'] = 999
        self.assertFalse(getir.get_last_getir_status()['had_fetch_error'])
        self.assertEqual(getir.get_last_getir_status()['restaurant_list_failures'], 0)

    def test_arama_girisi_durumu_sifirlar(self):
        # search_dish_in_city_getir onceki aramadan kalan hata bayragini
        # tasimamali. Gercek agi tetiklememek icin get_restaurants'i
        # bos sonuc donecek sekilde degistiriyoruz.
        getir._mark_restaurant_list_failure()
        self.assertTrue(getir.get_last_getir_status()['had_fetch_error'])

        original = getir.get_restaurants
        getir.get_restaurants = lambda *a, **k: {'data': {'items': []}}
        try:
            getir.search_dish_in_city_getir('istanbul', 'lahmacun', max_stores=5)
        finally:
            getir.get_restaurants = original

        self.assertFalse(getir.get_last_getir_status()['had_fetch_error'])

    def test_restaurant_listesi_hata_verirse_isaretlenir_ve_cokmez(self):
        original = getir.get_restaurants
        getir.get_restaurants = lambda *a, **k: (_ for _ in ()).throw(
            getir.requests.RequestException('bagli degil')
        )
        try:
            result = getir.search_dish_in_city_getir('istanbul', 'lahmacun', max_stores=5)
        finally:
            getir.get_restaurants = original

        self.assertEqual(result, [])
        status = getir.get_last_getir_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertGreaterEqual(status['restaurant_list_failures'], 1)


class TestTrendyolFetchStatus(unittest.TestCase):
    """Getir/Migros ile ayni desen: istek hatalari artik sessizce
    yutulmuyor, get_last_trendyol_status() ile disariya yansiyor."""

    def setUp(self):
        trendyol._reset_trendyol_status()
        self.addCleanup(trendyol._reset_trendyol_status)

    def test_reset_sifirlar(self):
        trendyol._mark_restaurant_fetch_failure()
        trendyol._reset_trendyol_status()
        self.assertEqual(
            trendyol.get_last_trendyol_status(),
            {'had_fetch_error': False, 'restaurant_fetch_failures': 0},
        )

    def test_hata_isaretlenir(self):
        trendyol._mark_restaurant_fetch_failure()
        status = trendyol.get_last_trendyol_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['restaurant_fetch_failures'], 1)

    def test_hata_yoksa_bayrak_kalkmaz(self):
        self.assertFalse(trendyol.get_last_trendyol_status()['had_fetch_error'])

    def test_get_last_trendyol_status_kopya_dondurur(self):
        status = trendyol.get_last_trendyol_status()
        status['had_fetch_error'] = True
        self.assertFalse(trendyol.get_last_trendyol_status()['had_fetch_error'])

    def test_get_trendyol_restaurants_hata_verirse_isaretler_ve_cokmez(self):
        original = trendyol.request_json
        trendyol.request_json = lambda *a, **k: (_ for _ in ()).throw(
            trendyol.requests.RequestException('baglanti yok')
        )
        try:
            result = trendyol.get_trendyol_restaurants(41.0, 29.0, query='lahmacun')
        finally:
            trendyol.request_json = original

        self.assertEqual(result, {})
        status = trendyol.get_last_trendyol_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['restaurant_fetch_failures'], 1)

    def test_arama_girisi_durumu_sifirlar(self):
        # city_id=34 (istanbul) CITY_SEARCH_POINTS'te 12 koordinat noktasi
        # tasir; menu_results bos kalirsa her nokta icin gercek aga cikan
        # fallback tetiklenir (collect_all_trendyol_restaurants_by_coords).
        # Bunu onlemek icin hem ana aramayi hem fallback'i mock'luyoruz VE
        # CITY_SEARCH_POINTS'te olmayan, tek koordinatli bir sehir seciyoruz.
        self.assertNotIn('mersin', trendyol.CITY_SEARCH_POINTS)
        mersin_id = next(cid for cid, slug in trendyol.CITY_SLUG_BY_ID.items() if slug == 'mersin')

        trendyol._mark_restaurant_fetch_failure()
        self.assertTrue(trendyol.get_last_trendyol_status()['had_fetch_error'])

        original_search = trendyol.get_trendyol_restaurants
        original_fallback = trendyol.get_trendyol_restaurants_by_coords
        trendyol.get_trendyol_restaurants = lambda *a, **k: {'restaurants': []}
        trendyol.get_trendyol_restaurants_by_coords = lambda *a, **k: {'restaurants': []}
        try:
            trendyol.search_dish_in_city_trendyol(
                supplier_id=None, city_id=mersin_id, query='lahmacun', max_stores=5
            )
        finally:
            trendyol.get_trendyol_restaurants = original_search
            trendyol.get_trendyol_restaurants_by_coords = original_fallback

        self.assertFalse(trendyol.get_last_trendyol_status()['had_fetch_error'])


class TestGetirApiErrorPayload(unittest.TestCase):
    """Getir hizmet disi bolgede HTTP 200 + result.error dondurur (canli
    dogrulandi 2026-11-04: 12 sehrin hepsinde NoNearRestaurantAvailable).
    Bu, bos sayfalama sonundan farkli ve sessiz kalmamali."""

    ERROR_PAYLOAD = {
        'data': {},
        'result': {'code': 13, 'error': 'NoNearRestaurantAvailableForLocationError'},
    }

    def setUp(self):
        getir._reset_getir_status()
        self.addCleanup(getir._reset_getir_status)

    def test_result_error_fetch_hatasi_sayilir(self):
        with mock.patch.object(getir, 'get_restaurants', return_value=self.ERROR_PAYLOAD):
            rows = getir.search_getir_by_coords(41.0, 29.0, 'lahmacun')
        self.assertEqual(rows, [])
        status = getir.get_last_getir_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['restaurant_list_failures'], 1)

    def test_hatasiz_bos_sayfa_hata_sayilmaz(self):
        payload = {'data': {'restaurants': []}, 'result': {'code': 0}}
        with mock.patch.object(getir, 'get_restaurants', return_value=payload):
            getir.search_getir_by_coords(41.0, 29.0, 'lahmacun')
        self.assertFalse(getir.get_last_getir_status()['had_fetch_error'])


class TestTrendyolSearchBudget(unittest.TestCase):
    """Eslesmeyen sorguda her koordinat noktasi 2000+ restoranlik tam tarama
    tetikliyordu (nokta basina 5-23 sn, istanbul'da 12 nokta) ve platform
    timeout'u (55 sn) asiliyordu; timeout sonrasi thread'ler de calismaya
    devam ediyordu. Artik arama kendi butcesinde durur."""

    def setUp(self):
        trendyol._reset_trendyol_status()
        self.addCleanup(trendyol._reset_trendyol_status)

    def test_butce_bitince_kalan_noktalar_atlanir(self):
        points = [{'lat': 1.0 + i, 'lng': 1.0} for i in range(5)]
        with mock.patch.object(trendyol, 'SEARCH_BUDGET_SECONDS', 0),              mock.patch.object(trendyol, '_candidate_coords_for_city', return_value=points),              mock.patch.object(trendyol, 'search_trendyol_by_coords', return_value=[]) as search:
            trendyol.search_dish_in_city_trendyol(None, 34, 'lahmacun', max_stores=5)
        # Ilk nokta her zaman denenir; butce 0 oldugu icin gerisi atlanir.
        self.assertEqual(search.call_count, 1)

    def test_butce_yeterliyse_tum_noktalar_denenir(self):
        points = [{'lat': 1.0 + i, 'lng': 1.0} for i in range(3)]
        with mock.patch.object(trendyol, '_candidate_coords_for_city', return_value=points),              mock.patch.object(trendyol, 'search_trendyol_by_coords', return_value=[]) as search:
            trendyol.search_dish_in_city_trendyol(None, 34, 'lahmacun', max_stores=5)
        self.assertEqual(search.call_count, 3)

    def test_tam_tarama_deadline_gecince_sayfalamayi_keser(self):
        page = {
            'restaurants': [{'id': 1, 'name': 'A'}],
            'links': {'next': {'href': 'page=2&pageSize=50'}},
        }
        with mock.patch.object(trendyol, 'get_trendyol_restaurants_by_coords', return_value=page) as fetch:
            trendyol.collect_all_trendyol_restaurants_by_coords(1.0, 1.0, deadline=0)
        self.assertEqual(fetch.call_count, 1)


class TestYemeksepetiFetchStatus(unittest.TestCase):
    """Ayni desen: bloklanma sinyali artik yalnizca print degil,
    get_last_yemeksepeti_status() ile de disariya yansiyor."""

    def setUp(self):
        yemeksepeti._reset_yemeksepeti_status()
        self.addCleanup(yemeksepeti._reset_yemeksepeti_status)

    def test_reset_sifirlar(self):
        yemeksepeti._mark_possibly_blocked()
        yemeksepeti._reset_yemeksepeti_status()
        self.assertEqual(
            yemeksepeti.get_last_yemeksepeti_status(),
            {'had_fetch_error': False, 'blocked_batches': 0},
        )

    def test_blok_isaretlenir(self):
        yemeksepeti._mark_possibly_blocked()
        status = yemeksepeti.get_last_yemeksepeti_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['blocked_batches'], 1)

    def test_hata_yoksa_bayrak_kalkmaz(self):
        self.assertFalse(yemeksepeti.get_last_yemeksepeti_status()['had_fetch_error'])

    def test_get_last_yemeksepeti_status_kopya_dondurur(self):
        status = yemeksepeti.get_last_yemeksepeti_status()
        status['had_fetch_error'] = True
        self.assertFalse(yemeksepeti.get_last_yemeksepeti_status()['had_fetch_error'])

    def test_cache_hit_yolu_durumu_sifirlar_ag_kullanmaz(self):
        # search_dish_in_city_yemeksepeti basinda reset var; cache doluysa
        # Playwright hic calismadan erken donuyor. Once bayragi kirletip
        # cache'i doldurarak reset'in gercekten calistigini dogruluyoruz.
        yemeksepeti._mark_possibly_blocked()
        self.assertTrue(yemeksepeti.get_last_yemeksepeti_status()['had_fetch_error'])

        ys_city = yemeksepeti.YS_CITY_SLUGS.get('istanbul', 'istanbul')
        yemeksepeti._vendor_cache[ys_city] = ([], yemeksepeti.time.time())
        self.addCleanup(yemeksepeti._vendor_cache.pop, ys_city, None)

        result = yemeksepeti.search_dish_in_city_yemeksepeti('istanbul', 'lahmacun', max_stores=5)

        self.assertEqual(result, [])
        self.assertFalse(yemeksepeti.get_last_yemeksepeti_status()['had_fetch_error'])

    def test_bloklanmis_bos_sonuc_cachelenmez(self):
        # Canli testte bulundu (2026-08-16): bloklanma sonucu 2 saatlik
        # cache'e yazilirsa sonraki cagri cache-hit yoluna girer, uyari
        # bir daha hic uretilmez. _should_cache_vendor_records bunu engeller.
        yemeksepeti._mark_possibly_blocked()
        self.assertFalse(yemeksepeti._should_cache_vendor_records([]))

    def test_normal_bos_sonuc_cachelenir(self):
        # had_fetch_error yoksa bos sonuc "o sehirde gercekten yok" demektir,
        # cachelenmesi dogrudur.
        self.assertTrue(yemeksepeti._should_cache_vendor_records([]))

    def test_dolu_sonuc_her_zaman_cachelenir(self):
        yemeksepeti._mark_possibly_blocked()
        self.assertTrue(yemeksepeti._should_cache_vendor_records([{'x': 1}]))


class _FakePage:
    """Playwright page taklidi: goto/reload hep ayni HTTP durumunu dondurur."""

    def __init__(self, status):
        self.status = status
        self.goto_calls = 0
        self.reload_calls = 0

    async def route(self, *a, **k):
        pass

    async def unroute(self, *a, **k):
        pass

    async def wait_for_timeout(self, ms):
        pass

    async def goto(self, url, **k):
        self.goto_calls += 1
        return types.SimpleNamespace(status=self.status)

    async def reload(self, **k):
        self.reload_calls += 1
        return types.SimpleNamespace(status=self.status)


def _fake_playwright_modules(page):
    class Ctx:
        async def new_page(self):
            return page

    class Browser:
        async def new_context(self, **k):
            return Ctx()

        async def close(self):
            pass

    class Chromium:
        async def launch(self, **k):
            return Browser()

    class Manager:
        async def __aenter__(self):
            return types.SimpleNamespace(chromium=Chromium())

        async def __aexit__(self, *exc):
            return False

    api = types.ModuleType('playwright.async_api')
    api.async_playwright = lambda: Manager()
    pkg = types.ModuleType('playwright')
    pkg.async_api = api
    return {'playwright': pkg, 'playwright.async_api': api}


class TestYemeksepetiBotBlock(unittest.TestCase):
    """Site bot dogrulamasi icin 403 donuyor (canli, 2026-11-04). Provider bunu
    asmaya calismaz ama 3 deneme x 2 seed x 35 sn + 60 sn event beklemesiyle
    dakikalarca da harcamamali: 403/429 gorunce hemen vazgecer ve isaretler."""

    PAIRS = [('h811', 'a'), ('abcd', 'b')]

    def setUp(self):
        yemeksepeti._reset_yemeksepeti_status()
        self.addCleanup(yemeksepeti._reset_yemeksepeti_status)

    def _run(self, status):
        page = _FakePage(status)
        with mock.patch.dict(sys.modules, _fake_playwright_modules(page)),              mock.patch.object(yemeksepeti, '_BATCH_WAIT_SECONDS', 0.05):
            records = asyncio.run(yemeksepeti._fetch_all_vendors_async(self.PAIRS, 'istanbul'))
        return page, records

    def test_403_ilk_denemede_vazgecilir_ve_isaretlenir(self):
        for status in (403, 429):
            yemeksepeti._reset_yemeksepeti_status()
            page, records = self._run(status)
            self.assertEqual(records, [])
            self.assertEqual((page.goto_calls, page.reload_calls), (1, 0), status)
            state = yemeksepeti.get_last_yemeksepeti_status()
            self.assertTrue(state['had_fetch_error'])
            self.assertEqual(state['blocked_batches'], 1)

    def test_200_ise_eski_akis_surer(self):
        page, records = self._run(200)
        # Iki seed sayfasi da acilir, kalan 2 deneme reload ile yapilir.
        self.assertEqual((page.goto_calls, page.reload_calls), (len(yemeksepeti._SEED_REST_URLS), 2))
        self.assertEqual(records, [])


class TestTiklagelsinHaversine(unittest.TestCase):
    def test_ayni_nokta_sifir(self):
        self.assertEqual(tiklagelsin._haversine_km(41.0082, 28.9784, 41.0082, 28.9784), 0.0)

    def test_istanbul_ankara_bilinen_mesafe(self):
        # Kus ucusu gercek mesafe ~350 km; genis tolerans yeterli.
        km = tiklagelsin._haversine_km(41.0082, 28.9784, 39.9334, 32.8597)
        self.assertAlmostEqual(km, 350, delta=15)

    def test_simetrik(self):
        a = tiklagelsin._haversine_km(41.0, 29.0, 39.9, 32.8)
        b = tiklagelsin._haversine_km(39.9, 32.8, 41.0, 29.0)
        self.assertAlmostEqual(a, b, places=6)


class TestTiklagelsinMatchesQuery(unittest.TestCase):
    def test_and_ve_esanlamli_acik(self):
        self.assertTrue(tiklagelsin._matches_query('tavuk burger', 'Chicken Royale Burger Menu'))
        self.assertTrue(tiklagelsin._matches_query('whopper', 'Whopper® Menü'))
        self.assertTrue(tiklagelsin._matches_query('patates', 'King Fries'))

    def test_and_biri_eksikse_eslesmez(self):
        self.assertFalse(tiklagelsin._matches_query('tavuk burger', 'Chicken Royale Menu'))

    def test_3_harf_alti_atlanir(self):
        self.assertTrue(tiklagelsin._matches_query('ab', 'Alakasiz Urun'))


class TestTiklagelsinParseProduct(unittest.TestCase):
    def test_price_unit_her_zaman_major(self):
        row = tiklagelsin._parse_product(
            {'name': 'BK Prime', 'id': 'sid1', 'isActive': True},
            'Popüler',
            {'name': 'Whopper® Menü', 'productId': 'p1', 'price': 435, 'discountedPrice': None},
            'https://store',
        )
        self.assertEqual(row['price_unit'], 'major')
        self.assertEqual(row['price'], 435.0)
        self.assertEqual(row['currency'], 'TRY')  # kaynakta 'TL', semaya cevrilir
        self.assertEqual(row['site'], 'Tıkla Gelsin')
        self.assertEqual(row['source_type'], 'menu_item')

    def test_indirim_fiyattan_kucukse_korunur(self):
        row = tiklagelsin._parse_product(
            {'name': 'X', 'id': 's1'}, 'Kat',
            {'name': 'Y', 'price': 100, 'discountedPrice': 80}, 'url',
        )
        self.assertEqual(row['discounted'], 80.0)

    def test_indirim_fiyattan_kucuk_degilse_sifirlanir(self):
        row = tiklagelsin._parse_product(
            {'name': 'X', 'id': 's1'}, 'Kat',
            {'name': 'Y', 'price': 100, 'discountedPrice': 100}, 'url',
        )
        self.assertEqual(row['discounted'], 0.0)

    def test_discounted_none_ise_sifir(self):
        row = tiklagelsin._parse_product(
            {'name': 'X', 'id': 's1'}, 'Kat',
            {'name': 'Y', 'price': 100, 'discountedPrice': None}, 'url',
        )
        self.assertEqual(row['discounted'], 0.0)

    def test_in_stock_store_isactive_yansitir(self):
        row_active = tiklagelsin._parse_product({'id': 's1', 'isActive': True}, 'K', {'name': 'Y', 'price': 1}, 'u')
        row_inactive = tiklagelsin._parse_product({'id': 's1', 'isActive': False}, 'K', {'name': 'Y', 'price': 1}, 'u')
        self.assertTrue(row_active['in_stock'])
        self.assertFalse(row_inactive['in_stock'])


class TestTiklagelsinFetchStatus(unittest.TestCase):
    """Diger dort provider ile ayni desen: sitemap/detail/catalog hatalari
    sessizce yutulmuyor, get_last_tiklagelsin_status() ile disariya yansiyor."""

    def setUp(self):
        tiklagelsin._reset_tiklagelsin_status()
        self.addCleanup(tiklagelsin._reset_tiklagelsin_status)

    def test_reset_sifirlar(self):
        tiklagelsin._mark_sitemap_failure()
        tiklagelsin._mark_detail_failure()
        tiklagelsin._mark_catalog_failure()
        tiklagelsin._reset_tiklagelsin_status()
        self.assertEqual(
            tiklagelsin.get_last_tiklagelsin_status(),
            {
                'had_fetch_error': False,
                'sitemap_failures': 0,
                'detail_failures': 0,
                'catalog_failures': 0,
            },
        )

    def test_her_hata_turu_ayri_sayilir(self):
        tiklagelsin._mark_detail_failure()
        tiklagelsin._mark_detail_failure()
        tiklagelsin._mark_catalog_failure()
        status = tiklagelsin.get_last_tiklagelsin_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['detail_failures'], 2)
        self.assertEqual(status['catalog_failures'], 1)
        self.assertEqual(status['sitemap_failures'], 0)

    def test_hata_yoksa_bayrak_kalkmaz(self):
        self.assertFalse(tiklagelsin.get_last_tiklagelsin_status()['had_fetch_error'])

    def test_get_last_status_kopya_dondurur(self):
        status = tiklagelsin.get_last_tiklagelsin_status()
        status['had_fetch_error'] = True
        self.assertFalse(tiklagelsin.get_last_tiklagelsin_status()['had_fetch_error'])

    def test_bilinmeyen_sehir_ag_kullanmadan_bos_doner(self):
        original = tiklagelsin._get_sitemap_pairs
        tiklagelsin._get_sitemap_pairs = lambda: (_ for _ in ()).throw(
            AssertionError('bilinmeyen sehirde sitemap hic cekilmemeli')
        )
        try:
            result = tiklagelsin.search_dish_in_city_tiklagelsin('bilinmeyen-sehir-xyz', 'whopper', max_stores=5)
        finally:
            tiklagelsin._get_sitemap_pairs = original
        self.assertEqual(result, [])

    def test_sitemap_bos_donerse_isaretlenir_ve_cokmez(self):
        original = tiklagelsin._get_sitemap_pairs
        tiklagelsin._get_sitemap_pairs = lambda: []
        try:
            result = tiklagelsin.search_dish_in_city_tiklagelsin('istanbul', 'whopper', max_stores=5)
        finally:
            tiklagelsin._get_sitemap_pairs = original
        self.assertEqual(result, [])

    def test_sehir_normalize_ve_alias_calisir(self):
        # 'Bodrum' -> CITY_ALIASES ile 'mugla'ya duser; buyuk harf/Turkce
        # karakter de normalize edilir. Ag'a hic cikilmadan dogrulaniyor.
        calls = []
        original = tiklagelsin._get_sitemap_pairs
        tiklagelsin._get_sitemap_pairs = lambda: (calls.append(1), [])[1]
        try:
            tiklagelsin.search_dish_in_city_tiklagelsin('BODRUM', 'whopper', max_stores=5)
            tiklagelsin.search_dish_in_city_tiklagelsin('İstanbul', 'whopper', max_stores=5)
        finally:
            tiklagelsin._get_sitemap_pairs = original
        # Her iki sehir de CITY_COORDS/CITY_ALIASES'te taniniyor, o yuzden
        # sitemap cagrisi ikisinde de tetiklenmeli (bilinmeyen sehirde
        # tetiklenmeyecegini yukaridaki test zaten dogruladi).
        self.assertEqual(len(calls), 2)


class TestTiklagelsinGeoIndex(unittest.TestCase):
    """Sitemap'te koordinat yok; eskiden her aramada ulusal havuzdan rastgele
    300 magaza seciliyordu (~%10 kapsam, ayni sorgu farkli sonuc verirdi).
    Artik store-detail koordinatlari kalici dizinde birikir, sehir filtresi
    dizinden yapilir ve her arama indekslenmemis magazalardan devam eder."""

    IN_CITY = (41.01, 28.98)   # istanbul merkezine yakin
    OUT_CITY = (39.93, 32.86)  # ankara
    PAIRS = [('brand', f'shop{i}-s-0000000{i}') for i in range(5)]  # ilk 3'u istanbul

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.coords = {slug: (self.IN_CITY if i < 3 else self.OUT_CITY)
                       for i, (_, slug) in enumerate(self.PAIRS)}
        self.extra_detail = {}
        self.detail_calls = []
        self.catalog_calls = []

        def detail(brand, slug):
            self.detail_calls.append(slug)
            lat, lng = self.coords[slug]
            return {'id': 'id-' + slug, 'name': 'Store ' + slug, 'latitude': lat,
                    'longitude': lng, 'isActive': True, **self.extra_detail.get(slug, {})}

        def catalog(store_id):
            self.catalog_calls.append(store_id)
            return {'categoriesBasedOnSalesChannel': [{'categories': [
                {'name': 'Menu', 'products': [{'name': 'Whopper Menu', 'price': 100, 'productId': 'p1'}]}
            ]}]}

        for patcher in (
            mock.patch.object(tiklagelsin, '_GEO_CACHE_PATH', Path(tmp.name) / 'geo.json'),
            mock.patch.object(tiklagelsin, '_get_sitemap_pairs', return_value=list(self.PAIRS)),
            mock.patch.object(tiklagelsin, '_fetch_store_detail', side_effect=detail),
            mock.patch.object(tiklagelsin, '_fetch_store_catalog', side_effect=catalog),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        tiklagelsin._geo['entries'] = None
        self.addCleanup(tiklagelsin._geo.update, entries=None)
        tiklagelsin._reset_tiklagelsin_status()
        self.addCleanup(tiklagelsin._reset_tiklagelsin_status)

    def search(self, max_stores=300):
        return tiklagelsin.search_dish_in_city_tiklagelsin('istanbul', 'whopper', max_stores=max_stores)

    def test_katalog_yalniz_sehir_icindeki_magazalar_icin_cekilir(self):
        rows = self.search()
        self.assertEqual(len(rows), 3)
        self.assertEqual(sorted(self.catalog_calls), ['id-shop0-s-00000000', 'id-shop1-s-00000001', 'id-shop2-s-00000002'])

    def test_ikinci_arama_detaylari_tekrar_cekmez(self):
        self.search()
        self.detail_calls.clear()
        self.assertEqual(len(self.search()), 3)
        self.assertEqual(self.detail_calls, [])

    def test_her_arama_indekslenmemis_magazalardan_devam_eder(self):
        for _ in range(3):
            self.search(max_stores=2)
        self.assertEqual(len(self.detail_calls), 5)
        self.assertEqual(len(set(self.detail_calls)), 5)  # hicbiri tekrar cekilmedi
        self.assertEqual(len(self.search()), 3)

    def test_dizin_diske_yazilir_ve_yeniden_baslatmada_yuklenir(self):
        self.search()
        tiklagelsin._geo['entries'] = None  # surec yeniden basladi
        self.detail_calls.clear()
        self.assertEqual(len(self.search()), 3)
        self.assertEqual(self.detail_calls, [])

    def test_eski_kayit_yeniden_cekilir(self):
        self.search()
        for entry in tiklagelsin._geo['entries'].values():
            entry['t'] = 0
        self.detail_calls.clear()
        self.search()
        self.assertEqual(len(self.detail_calls), 5)

    def test_kesif_butcesi_bitince_detay_istegi_atilmaz(self):
        with mock.patch.object(tiklagelsin, '_DISCOVERY_BUDGET_SECONDS', 0):
            rows = self.search()
        self.assertEqual(self.detail_calls, [])
        self.assertEqual(rows, [])

    def test_dizine_yalniz_gerekli_alanlar_yazilir(self):
        # store-detail yaniti magaza basina onlarca KB (canli: 900 magaza = 24 MB).
        self.extra_detail['shop0-s-00000000'] = {'bigBlob': 'x' * 1000}
        self.search()
        entry = tiklagelsin._geo['entries']['brand/shop0-s-00000000']
        self.assertLessEqual(
            set(entry), {'id', 'name', 'latitude', 'longitude', 'isActive', 'isKKTC', 't'}
        )
        self.assertNotIn('bigBlob', entry)

    def test_kktc_magazalari_dislanir(self):
        self.extra_detail['shop0-s-00000000'] = {'isKKTC': True}
        self.assertEqual(len(self.search()), 2)


class TestTiklagelsinCatalogNotFound(unittest.TestCase):
    """Sitemap'teki magazalarin ~%7'sinin katalogu yok: isActive=True iken
    400 StoreCatalogNotFound doner (canli, istanbul: 268'de 19, her seferinde
    ayni magazalar). Bu veri eksigi degil, magazanin menusu yok; hata sayilirsa
    uyari her aramada yanar ve gercek hatalari gizler."""

    def setUp(self):
        tiklagelsin._reset_tiklagelsin_status()
        self.addCleanup(tiklagelsin._reset_tiklagelsin_status)

    @staticmethod
    def _http_error(status, body):
        response = tiklagelsin._requests.Response()
        response.status_code = status
        response._content = body.encode('utf-8')
        return tiklagelsin._requests.HTTPError(response=response)

    def _fetch(self, error):
        with mock.patch.object(tiklagelsin, '_auth_headers', return_value={}),              mock.patch.object(tiklagelsin, 'request_json', side_effect=error):
            return tiklagelsin._fetch_store_catalog('store-1')

    def test_catalog_not_found_hata_sayilmaz(self):
        result = self._fetch(self._http_error(400, '{"message":"StoreCatalogNotFound","code":0}'))
        self.assertIsNone(result)
        status = tiklagelsin.get_last_tiklagelsin_status()
        self.assertFalse(status['had_fetch_error'])
        self.assertEqual(status['catalog_failures'], 0)

    def test_baska_400_hata_sayilir(self):
        self._fetch(self._http_error(400, '{"message":"InvalidStoreId"}'))
        status = tiklagelsin.get_last_tiklagelsin_status()
        self.assertTrue(status['had_fetch_error'])
        self.assertEqual(status['catalog_failures'], 1)

    def test_sunucu_hatasi_sayilir(self):
        self._fetch(self._http_error(500, 'StoreCatalogNotFound'))  # yalniz 400 muaf
        self.assertEqual(tiklagelsin.get_last_tiklagelsin_status()['catalog_failures'], 1)


class TestTiklagelsinPlatformListed(unittest.TestCase):
    def test_platform_timeout_sozlugunde_var(self):
        import yemek2
        self.assertIn('tiklagelsin', yemek2.PLATFORM_TIMEOUT_SECONDS)

    def test_options_endpoint_listeliyor(self):
        from fastapi.testclient import TestClient
        from yemek_mobil.app import app
        platforms = TestClient(app).get('/options').json()['platforms']
        self.assertIn('tiklagelsin', platforms)



class TestMigrosMahalleKoordinat(unittest.TestCase):
    def setUp(self):
        import providers.geocode as geocode
        self.geocode = geocode
        p = mock.patch.object(geocode, '_cache', {
            'büyükçekmece|güzelce|istanbul': [41.0, 28.5],
            'kadıköy|yok|istanbul': None,
        })
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(geocode, '_enqueue')
        self.enqueue = q.start()
        self.addCleanup(q.stop)

    def test_basliktan_ilce_ve_mahalle(self):
        self.assertEqual(
            self.geocode.parse_migros_location('Sandviç Kulubü, Büyükçekmece (Güzelce Mah.)'),
            ('Büyükçekmece', 'Güzelce'),
        )
        self.assertEqual(
            self.geocode.parse_migros_location('Bey, Ataşehir (Yeni Çamlıca Mah.)'),
            ('Ataşehir', 'Yeni Çamlıca'),
        )
        self.assertIsNone(self.geocode.parse_migros_location('Mahallesiz Restoran'))

    def test_onbellekteki_koordinat_eklenir_eksik_kuyruga_gider(self):
        rows = [
            {'store_title': 'A, Büyükçekmece (Güzelce Mah.)'},
            {'store_title': 'B, Kadıköy (Yok Mah.)'},
            {'store_title': 'C, Şişli (Merkez Mah.)'},
        ]
        self.geocode.attach_migros_coords(rows, 'Istanbul')
        self.assertEqual((rows[0]['store_lat'], rows[0]['store_lon']), (41.0, 28.5))
        self.assertTrue(rows[0]['distance_approx'])
        self.assertNotIn('store_lat', rows[1])  # bulunamamis mahalle tekrar sorulmaz
        self.assertNotIn('store_lat', rows[2])
        self.enqueue.assert_called_once_with('şişli|merkez|istanbul', ('Şişli', 'Merkez', 'Istanbul'))

    def test_yaklasik_koordinat_mesafe_siralamasina_girer(self):
        from yemek2 import sort_results
        rows = [
            {'store_title': 'uzak', 'distance_km': 30.0},
            {'store_title': 'migros', 'store_lat': 41.0, 'store_lon': 28.98},
            {'store_title': 'bilinmiyor'},
        ]
        out = sort_results(rows, 'distance', 41.0082, 28.9784)
        self.assertEqual([r['store_title'] for r in out], ['migros', 'uzak', 'bilinmiyor'])
        self.assertLess(out[0]['distance_km'], 1.5)


if __name__ == '__main__':
    unittest.main()
