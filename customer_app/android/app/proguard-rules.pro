# Keep Razorpay classes in release builds.
-keepattributes *Annotation*
-dontwarn com.razorpay.**
-dontwarn proguard.annotation.**
-keep class com.razorpay.** {*;}
-optimizations !method/inlining/
-keepclasseswithmembers class * { public void onPayment*(...); }
