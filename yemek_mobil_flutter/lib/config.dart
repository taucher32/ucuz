import 'package:flutter/foundation.dart';

class AppConfig {
  static const bool logHttp = bool.fromEnvironment(
    'LOG_HTTP',
    defaultValue: false,
  );

  static const String _apiBaseUrlOverride = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );

  static String get apiBaseUrl =>
      _apiBaseUrlOverride.isNotEmpty ? _apiBaseUrlOverride : _defaultApiBaseUrl;

  static const String _productionApiBaseUrl = 'https://ucuz-api.fly.dev';

  static String get _defaultApiBaseUrl {
    if (kDebugMode) {
      if (kIsWeb) {
        return 'http://127.0.0.1:8000';
      }
      if (defaultTargetPlatform == TargetPlatform.android) {
        return 'http://10.0.2.2:8000';
      }
      return 'http://127.0.0.1:8000';
    }
    return _productionApiBaseUrl;
  }

  static const String supabaseUrl = String.fromEnvironment(
    'SUPABASE_URL',
    defaultValue: '',
  );

  static const String supabaseAnonKey = String.fromEnvironment(
    'SUPABASE_ANON_KEY',
    defaultValue: '',
  );

  static const String _bannerAdUnitIdProd =
      'ca-app-pub-8457022819902146/8268932205';
  static const String _interstitialAdUnitIdProd =
      'ca-app-pub-8457022819902146/3836918519';

  // Google'in resmi Android test reklam birimleri.
  static const String _bannerAdUnitIdTest =
      'ca-app-pub-3940256099942544/6300978111';
  static const String _interstitialAdUnitIdTest =
      'ca-app-pub-3940256099942544/1033173712';

  static String get bannerAdUnitId =>
      kDebugMode ? _bannerAdUnitIdTest : _bannerAdUnitIdProd;

  static String get interstitialAdUnitId =>
      kDebugMode ? _interstitialAdUnitIdTest : _interstitialAdUnitIdProd;
}
