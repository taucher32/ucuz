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
}
