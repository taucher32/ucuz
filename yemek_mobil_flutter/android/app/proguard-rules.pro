# AdMob'un getirdigi WorkManager 2.7.0 (Room 2.2) WorkDatabase_Impl'i reflection
# ile olusturuyor. AGP 9 R8'i bos constructor'i silince acilista
# "Failed to create an instance of androidx.work.impl.WorkDatabase" ile cokuyor.
-keep class * extends androidx.room.RoomDatabase { <init>(); }
