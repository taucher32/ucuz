class SearchResponse {
  final List<ResultItem> all;

  SearchResponse({required this.all});

  factory SearchResponse.fromJson(Map<String, dynamic> json) {
    final raw = (json['all'] as List? ?? []).cast<Map<String, dynamic>>();
    return SearchResponse(
      all: raw.map(ResultItem.fromJson).toList(),
    );
  }
}

class ResultItem {
  final String site;
  final String storeTitle;
  final String productName;
  final double price;
  final double discounted;
  final String category;
  final bool inStock;
  final String imageUrl;
  final String resultUrl;
  final String storeUrl;
  final String sourceType;
  final String verificationLevel;
  final double? distanceKm;
  final bool distanceApprox;

  ResultItem({
    required this.site,
    required this.storeTitle,
    required this.productName,
    required this.price,
    required this.discounted,
    required this.category,
    required this.inStock,
    required this.imageUrl,
    required this.resultUrl,
    required this.storeUrl,
    required this.sourceType,
    required this.verificationLevel,
    this.distanceKm,
    this.distanceApprox = false,
  });

  factory ResultItem.fromJson(Map<String, dynamic> json) {
    double toDouble(dynamic v) {
      if (v == null) return 0.0;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString()) ?? 0.0;
    }

    return ResultItem(
      site: (json['site'] ?? '').toString(),
      storeTitle: (json['store_title'] ?? '').toString(),
      productName: (json['product_name'] ?? '').toString(),
      price: toDouble(json['price']),
      discounted: toDouble(json['discounted']),
      category: (json['category'] ?? '').toString(),
      inStock: json['in_stock'] == null ? true : json['in_stock'] == true,
      imageUrl: (json['image_url'] ?? '').toString(),
      resultUrl: (json['result_url'] ?? '').toString(),
      storeUrl: (json['store_url'] ?? '').toString(),
      sourceType: (json['source_type'] ?? '').toString(),
      verificationLevel: (json['verification_level'] ?? 'verified').toString(),
      distanceKm: json['distance_km'] == null ? null : toDouble(json['distance_km']),
      distanceApprox: json['distance_approx'] == true,
    );
  }
}

class PopularPriceItem {
  final String platform;
  final String city;
  final String productName;
  final String storeTitle;
  final double lastPrice;
  final double lastDiscounted;
  final String imageUrl;

  PopularPriceItem({
    required this.platform,
    required this.city,
    required this.productName,
    required this.storeTitle,
    required this.lastPrice,
    required this.lastDiscounted,
    required this.imageUrl,
  });

  factory PopularPriceItem.fromJson(Map<String, dynamic> json) {
    double toDouble(dynamic v) {
      if (v == null) return 0.0;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString()) ?? 0.0;
    }

    return PopularPriceItem(
      platform: (json['platform'] ?? '').toString(),
      city: (json['city'] ?? '').toString(),
      productName: (json['product_name'] ?? '').toString(),
      storeTitle: (json['store_title'] ?? '').toString(),
      lastPrice: toDouble(json['last_price']),
      lastDiscounted: toDouble(json['last_discounted']),
      imageUrl: (json['image_url'] ?? '').toString(),
    );
  }
}
