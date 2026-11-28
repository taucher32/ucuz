import 'package:flutter/foundation.dart';
import 'package:google_mobile_ads/google_mobile_ads.dart';
import 'config.dart';

class AdsService {
  AdsService._();

  static const int interstitialEvery = 3;
  static int _leaveCount = 0;
  static InterstitialAd? _interstitialAd;

  static Future<void> init() async {
    await MobileAds.instance.initialize();
    _loadInterstitial();
  }

  static void _loadInterstitial() {
    InterstitialAd.load(
      adUnitId: AppConfig.interstitialAdUnitId,
      request: const AdRequest(),
      adLoadCallback: InterstitialAdLoadCallback(
        onAdLoaded: (ad) => _interstitialAd = ad,
        onAdFailedToLoad: (_) => _interstitialAd = null,
      ),
    );
  }

  /// Onceki arama sonuclari ekrandan ayrilirken (yeni arama baslatilirken)
  /// cagrilir. Belli araliklarla gecis reklami gosterip ardindan [proceed]'i
  /// calistirir; reklam gosterilmeyecekse dogrudan [proceed] calisir.
  static void onLeavingResults(VoidCallback proceed) {
    _leaveCount++;
    final ad = _interstitialAd;
    if (ad == null || _leaveCount % interstitialEvery != 0) {
      proceed();
      return;
    }
    _interstitialAd = null;
    ad.fullScreenContentCallback = FullScreenContentCallback(
      onAdDismissedFullScreenContent: (ad) {
        ad.dispose();
        _loadInterstitial();
        proceed();
      },
      onAdFailedToShowFullScreenContent: (ad, error) {
        ad.dispose();
        _loadInterstitial();
        proceed();
      },
    );
    ad.show();
  }

  static BannerAd createBannerAd({required VoidCallback onLoaded}) {
    final banner = BannerAd(
      adUnitId: AppConfig.bannerAdUnitId,
      size: AdSize.banner,
      request: const AdRequest(),
      listener: BannerAdListener(onAdLoaded: (_) => onLoaded()),
    );
    banner.load();
    return banner;
  }
}
