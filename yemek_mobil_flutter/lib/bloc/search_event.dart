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

  const SearchSubmitted({required this.query, required this.city});

  @override
  List<Object?> get props => [query, city];
}
