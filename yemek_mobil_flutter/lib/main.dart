import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:google_mobile_ads/google_mobile_ads.dart';
import 'ads_service.dart';
import 'api.dart';
import 'config.dart';
import 'models.dart';
import 'supabase_service.dart';
import 'theme.dart';
import 'bloc/search_bloc.dart';
import 'bloc/search_event.dart';
import 'bloc/search_state.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:geolocator/geolocator.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SupabaseService.init();
  if (!kIsWeb && (Platform.isAndroid || Platform.isIOS)) {
    await AdsService.init();
  }
  runApp(const YemekApp());
}

class YemekApp extends StatelessWidget {
  const YemekApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: AppTheme.build(),
      home: BlocProvider(
        create: (_) => SearchBloc(apiClient: ApiClient())
          ..add(const BackendStatusRequested())
          ..add(const LoadPopular()),
        child: const SearchPage(),
      ),
    );
  }
}

class SearchPage extends StatefulWidget {
  const SearchPage({super.key});

  @override
  State<SearchPage> createState() => _SearchPageState();
}

bool get _adsSupported =>
    !kIsWeb && (Platform.isAndroid || Platform.isIOS);

class _SearchPageState extends State<SearchPage> {
  final _queryCtrl = TextEditingController();
  final _cityCtrl = TextEditingController();
  bool _nearMe = false;
  BannerAd? _bannerAd;
  bool _bannerLoaded = false;

  @override
  void initState() {
    super.initState();
    if (_adsSupported) {
      _bannerAd = AdsService.createBannerAd(
        onLoaded: () {
          if (mounted) setState(() => _bannerLoaded = true);
        },
      );
    }
  }

  @override
  void dispose() {
    _queryCtrl.dispose();
    _cityCtrl.dispose();
    _bannerAd?.dispose();
    super.dispose();
  }

  /// Konumu ve basarisizsa nedenini dondurur; kullaniciya dogru mesaj gostermek icin.
  Future<(Position?, String?)> _resolvePosition() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      return (null, 'Konum servisi kapalı');
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      return (null, 'Konum izni verilmedi');
    }
    try {
      return (
        await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(
            accuracy: LocationAccuracy.medium,
            timeLimit: Duration(seconds: 15),
          ),
        ),
        null,
      );
    } catch (_) {
      // Taze konum gelmediyse (kapali alan vb.) cihazin son bilinen konumu yeterli.
      final last = await Geolocator.getLastKnownPosition();
      return (last, last == null ? 'Konum alınamadı (zaman aşımı)' : null);
    }
  }

  void _exitApp() {
    if (kIsWeb) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text("Web'de çıkış desteklenmiyor")),
      );
      return;
    }
    if (Platform.isWindows || Platform.isMacOS || Platform.isLinux) {
      exit(0);
    } else {
      // Mobile platformlarda uygulamayi kapatmak kullaniciya birakilir.
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Çıkış için geri tuşunu kullanın')),
      );
    }
  }

  Future<void> _search() async {
    final q = _queryCtrl.text.trim();
    final c = _cityCtrl.text.trim();
    double? lat;
    double? lon;
    var sortBy = 'price';
    if (_nearMe) {
      final (pos, error) = await _resolvePosition();
      if (pos == null) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text('$error. Fiyata göre sıralanıyor.'),
            ),
          );
        }
      } else {
        lat = pos.latitude;
        lon = pos.longitude;
        sortBy = 'distance';
      }
    }
    if (!mounted) return;
    final bloc = context.read<SearchBloc>();
    final leavingResults = bloc.state.results.isNotEmpty;
    void dispatchSearch() {
      bloc.add(SearchSubmitted(
        query: q,
        city: c,
        sortBy: sortBy,
        userLat: lat,
        userLon: lon,
      ));
    }

    if (_adsSupported && leavingResults) {
      AdsService.onLeavingResults(dispatchSearch);
    } else {
      dispatchSearch();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Ucuz'),
        actions: [
          IconButton(
            onPressed: () {
              context.read<SearchBloc>()
                ..add(const BackendStatusRequested())
                ..add(const LoadPopular());
            },
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            onPressed: _exitApp,
            icon: const Icon(Icons.exit_to_app),
          )
        ],
      ),
      bottomNavigationBar: _bannerLoaded && _bannerAd != null
          ? SizedBox(
              width: _bannerAd!.size.width.toDouble(),
              height: _bannerAd!.size.height.toDouble(),
              child: AdWidget(ad: _bannerAd!),
            )
          : null,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: BlocBuilder<SearchBloc, SearchState>(
            builder: (context, state) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TextField(
                    controller: _queryCtrl,
                    decoration: const InputDecoration(
                      hintText: 'Ürün',
                      prefixIcon: Icon(Icons.search),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _cityCtrl,
                          decoration: const InputDecoration(
                            hintText: 'Şehir',
                            prefixIcon: Icon(Icons.location_on_outlined),
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      FilledButton(
                        onPressed: state.loading || state.checkingBackend
                            ? null
                            : _search,
                        child: state.loading
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child:
                                    CircularProgressIndicator(strokeWidth: 2),
                              )
                            : Text(state.checkingBackend
                                ? 'Bağlanıyor...'
                                : 'Ara'),
                      ),
                    ],
                  ),
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Row(
                      children: [
                        Checkbox(
                          value: _nearMe,
                          onChanged: (v) => setState(() => _nearMe = v ?? false),
                        ),
                        const Expanded(
                          child: Text('Yakınıma göre sırala'),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),
                  if (!state.backendReady)
                    Container(
                      width: double.infinity,
                      margin: const EdgeInsets.only(bottom: 12),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Colors.amber.shade50,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: Colors.amber.shade200),
                      ),
                      child: Text(
                        state.checkingBackend
                            ? 'Arama servisi kontrol ediliyor...'
                            : 'Arama servisine bağlanılamadı. API açılınca yenile ile tekrar kontrol edebilirsiniz.',
                        style: TextStyle(color: Colors.amber.shade900),
                      ),
                    ),
                  if (SupabaseService.isConfigured &&
                      state.popular.isNotEmpty) ...[
                    Text('Popüler fiyatlar',
                        style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 8),
                    SizedBox(
                      height: 98,
                      child: ListView.separated(
                        scrollDirection: Axis.horizontal,
                        itemCount: state.popular.length,
                        separatorBuilder: (_, __) => const SizedBox(width: 10),
                        itemBuilder: (_, i) =>
                            _PopularCard(item: state.popular[i]),
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],
                  if (state.error.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(state.error,
                          style: const TextStyle(color: Colors.red)),
                    ),
                  Expanded(
                    child: state.results.isEmpty
                        ? Center(
                            child: Text(
                              state.loading ? 'Aranıyor...' : 'Sonuç yok',
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          )
                        : ListView.separated(
                            itemCount: state.results.length,
                            separatorBuilder: (_, __) =>
                                const SizedBox(height: 10),
                            itemBuilder: (_, i) =>
                                _ResultCard(item: state.results[i]),
                          ),
                  ),
                  if (kDebugMode && AppConfig.supabaseUrl.isEmpty)
                    const Padding(
                      padding: EdgeInsets.only(top: 8),
                      child: Text('Supabase bağlantısı kapalı',
                          style: TextStyle(color: Colors.grey)),
                    )
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _ResultCard extends StatelessWidget {
  final ResultItem item;
  const _ResultCard({required this.item});

  Future<void> _openResult(BuildContext context) async {
    final rawUrl = item.resultUrl.isNotEmpty ? item.resultUrl : item.storeUrl;
    if (rawUrl.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Bu sonuç için açılabilir bağlantı yok')),
      );
      return;
    }

    final uri = Uri.tryParse(rawUrl);
    if (uri == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Bağlantı geçersiz görünüyor')),
      );
      return;
    }

    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Bağlantı açılamadı')),
      );
    }
  }

  Widget _buildThumb(BuildContext context) {
    if (item.imageUrl.isNotEmpty) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: CachedNetworkImage(
          imageUrl: item.imageUrl,
          width: 48,
          height: 48,
          fit: BoxFit.cover,
          placeholder: (context, url) => Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(
              color: Colors.green.shade100,
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          errorWidget: (context, url, error) => _fallbackThumb(),
        ),
      );
    }
    return _fallbackThumb();
  }

  Widget _fallbackThumb() {
    return Container(
      width: 48,
      height: 48,
      decoration: BoxDecoration(
        color: Colors.green.shade50,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Center(
        child: Text(
          item.site.isEmpty ? '-' : item.site.substring(0, 1).toUpperCase(),
          style: const TextStyle(fontWeight: FontWeight.w700),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final hasDiscount = item.discounted > 0 &&
        (item.price == 0 || item.discounted < item.price);
    final hasVisiblePrice = item.price > 0;
    final price = hasVisiblePrice ? formatTl(item.price) : '';
    final disc = item.discounted > 0 ? formatTl(item.discounted) : '';
    final providerLabel = item.site.isEmpty ? 'Bilinmiyor' : item.site;
    final isPartial = item.verificationLevel == 'partial' ||
        item.sourceType == 'restaurant_match';
    final title = isPartial && item.productName.isNotEmpty
        ? '${item.productName} için eşleşen restoran'
        : item.productName;
    final canOpen = item.resultUrl.isNotEmpty || item.storeUrl.isNotEmpty;

    return Card(
      child: InkWell(
        onTap: canOpen ? () => _openResult(context) : null,
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildThumb(context),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 4),
                    Text(item.storeTitle,
                        style: Theme.of(context).textTheme.bodyMedium),
                    if (item.category.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          item.category,
                          style: const TextStyle(color: Colors.grey),
                        ),
                      ),
                    if (item.distanceKm != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          '${item.distanceApprox ? '~' : ''}${item.distanceKm!.toStringAsFixed(1).replaceAll('.', ',')} km uzakta',
                          style: const TextStyle(
                              color: Colors.blueGrey, fontWeight: FontWeight.w600),
                        ),
                      ),
                    if (isPartial)
                      const Padding(
                        padding: EdgeInsets.only(top: 6),
                        child: Text(
                          'Ürün doğrulanamadı, restoran eşleşmesi',
                          style: TextStyle(
                            color: Colors.orange,
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    if (canOpen)
                      const Padding(
                        padding: EdgeInsets.only(top: 6),
                        child: Text(
                          'Açmak için karta dokun',
                          style: TextStyle(
                            color: Colors.blueGrey,
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (hasVisiblePrice)
                        Text(price,
                            style: const TextStyle(fontWeight: FontWeight.w700))
                      else
                        Text(
                          isPartial ? 'Fiyat doğrulanamadı' : 'Fiyat yok',
                          style: const TextStyle(
                            color: Colors.orange,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      const SizedBox(width: 6),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: isPartial
                              ? Colors.orange.shade50
                              : Colors.green.shade50,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          providerLabel,
                          style: TextStyle(
                            color: isPartial
                                ? Colors.orange.shade800
                                : Colors.green.shade800,
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                  if (hasDiscount)
                    Text(disc,
                        style: const TextStyle(
                            color: Colors.red, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 6),
                  Text(item.inStock ? 'Stok var' : 'Stok yok',
                      style: TextStyle(
                          color: item.inStock ? Colors.green : Colors.red)),
                ],
              )
            ],
          ),
        ),
      ),
    );
  }
}

class _PopularCard extends StatelessWidget {
  final PopularPriceItem item;
  const _PopularCard({required this.item});

  @override
  Widget build(BuildContext context) {
    final price =
        item.lastDiscounted > 0 ? item.lastDiscounted : item.lastPrice;

    return Container(
      width: 220,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(item.productName, maxLines: 1, overflow: TextOverflow.ellipsis),
          const SizedBox(height: 4),
          Text(item.storeTitle,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Colors.grey)),
          const Spacer(),
          Text(formatTl(price),
              style: const TextStyle(fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

String formatTl(double v) {
  final kurus = (v * 100).round();
  return kurus % 100 == 0
      ? '${kurus ~/ 100} TL'
      : '${(kurus / 100).toStringAsFixed(2).replaceAll('.', ',')} TL';
}
