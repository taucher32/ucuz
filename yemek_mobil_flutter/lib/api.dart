import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'config.dart';
import 'models.dart';

class ApiException implements Exception {
  final String message;
  const ApiException(this.message);

  @override
  String toString() => message;
}

class ApiClient {
  static const Duration _healthTimeout = Duration(seconds: 8);
  static const Duration _searchTimeout = Duration(minutes: 3);

  final String baseUrl;
  ApiClient({String? baseUrl}) : baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  void _logRequest(String method, Uri url, {Object? body}) {
    if (!AppConfig.logHttp) return;
    debugPrint('[HTTP] $method $url');
    if (body != null) {
      debugPrint('[HTTP] body=$body');
    }
  }

  void _logResponse(http.Response res) {
    if (!AppConfig.logHttp) return;
    debugPrint('[HTTP] status=${res.statusCode} len=${res.body.length}');
  }

  Future<bool> isHealthy({Duration timeout = _healthTimeout}) async {
    final url = Uri.parse('$baseUrl/health');
    try {
      _logRequest('GET', url);
      final res = await http.get(url).timeout(timeout);
      _logResponse(res);
      return res.statusCode >= 200 && res.statusCode < 300;
    } on TimeoutException catch (e) {
      if (AppConfig.logHttp) debugPrint('[HTTP] health check timeout: $e');
      return false;
    } on SocketException catch (e) {
      if (AppConfig.logHttp) debugPrint('[HTTP] health check socket error: $e');
      return false;
    } on http.ClientException catch (e) {
      if (AppConfig.logHttp) debugPrint('[HTTP] health check client error: $e');
      return false;
    }
  }

  Future<SearchResponse> search({
    required String query,
    required String city,
    String sortBy = 'price',
    double? userLat,
    double? userLon,
  }) async {
    final url = Uri.parse('$baseUrl/search');
    final body = jsonEncode({
      'query': query,
      'city': city,
      'platform': 'all',
      'sort_by': sortBy,
      'user_lat': userLat,
      'user_lon': userLon,
      'max_stores': 500,
      'only_priced': false,
      'migros_parallel': false,
      'log_json': false,
      'include_raw': false,
    });

    try {
      _logRequest('POST', url, body: body);
      final res = await http.post(url, body: body, headers: {
        'Content-Type': 'application/json',
      }).timeout(_searchTimeout);
      _logResponse(res);

      if (res.statusCode >= 200 && res.statusCode < 300) {
        return SearchResponse.fromJson(jsonDecode(res.body));
      }

      if (res.statusCode == 503) {
        throw const ApiException(
          'Şu an çok fazla arama yapılıyor. Lütfen birkaç saniye sonra tekrar deneyin.',
        );
      }

      throw ApiException(
        'Arama servisi yanıt verdi ama işlem tamamlanamadı (${res.statusCode}).',
      );
    } on TimeoutException {
      throw const ApiException(
        'Arama beklenenden uzun sürdü. Sunucu hâlâ işliyor olabilir; lütfen tekrar deneyin veya platform sayısını azaltın.',
      );
    } on SocketException {
      throw ApiException(
        'Arama servisine bağlanılamadı. Uygulama backend hazır değil veya API adresi yanlış: $baseUrl',
      );
    } on http.ClientException {
      throw ApiException(
        'Arama servisine bağlanılamadı. Uygulama backend hazır değil veya API adresi yanlış: $baseUrl',
      );
    }
  }
}
