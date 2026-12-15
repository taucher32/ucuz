import 'package:supabase_flutter/supabase_flutter.dart';
import 'config.dart';
import 'models.dart';

class SupabaseService {
  static bool get isConfigured =>
      AppConfig.supabaseUrl.isNotEmpty && AppConfig.supabaseAnonKey.isNotEmpty;

  static Future<void> init() async {
    if (!isConfigured) return;
    await Supabase.initialize(
      url: AppConfig.supabaseUrl,
      publishableKey: AppConfig.supabaseAnonKey,
    );
  }

  static SupabaseClient? get client =>
      isConfigured ? Supabase.instance.client : null;

  static Future<List<PopularPriceItem>> fetchPopularPrices({
    int limit = 10,
  }) async {
    final c = client;
    if (c == null) return [];
    final res = await c
        .from('popular_prices')
        .select()
        .order('last_seen', ascending: false)
        .limit(limit);

    return (res as List)
        .cast<Map<String, dynamic>>()
        .map(PopularPriceItem.fromJson)
        .toList();
  }
}
