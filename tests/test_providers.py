"""providers/common.py ve provider sarmalayicilari icin birim testler.

Calistirma (proje kokunden):
    python -m unittest discover -s tests -t .
"""

import unittest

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


class TestTiklagelsinPlatformListed(unittest.TestCase):
    def test_platform_timeout_sozlugunde_var(self):
        import yemek2
        self.assertIn('tiklagelsin', yemek2.PLATFORM_TIMEOUT_SECONDS)

    def test_options_endpoint_listeliyor(self):
        from fastapi.testclient import TestClient
        from yemek_mobil.app import app
        platforms = TestClient(app).get('/options').json()['platforms']
        self.assertIn('tiklagelsin', platforms)


if __name__ == '__main__':
    unittest.main()
