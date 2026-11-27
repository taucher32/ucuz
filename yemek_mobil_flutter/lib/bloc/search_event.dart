import 'package:equatable/equatable.dart';

abstract class SearchEvent extends Equatable {
  const SearchEvent();

  @override
  List<Object?> get props => [];
}

class LoadPopular extends SearchEvent {
  const LoadPopular();
}

class BackendStatusRequested extends SearchEvent {
  const BackendStatusRequested();
}

class SearchSubmitted extends SearchEvent {
  final String query;
  final String city;
  final String sortBy;
  final double? userLat;
  final double? userLon;

  const SearchSubmitted({
    required this.query,
    required this.city,
    this.sortBy = 'price',
    this.userLat,
    this.userLon,
  });

  @override
  List<Object?> get props => [query, city, sortBy, userLat, userLon];
}
