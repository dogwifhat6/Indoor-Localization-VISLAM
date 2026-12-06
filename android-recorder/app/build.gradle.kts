plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "edu.ie415.vislam.recorder"
    compileSdk = 35
    defaultConfig {
        applicationId = "edu.ie415.vislam.recorder"
        minSdk = 28
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.0"
    }
    signingConfigs {
        getByName("debug") {
            // CI release builds point this at the shared release keystore so every published APK has the
            // same signature (see .github/workflows/recorder-release.yml). Local builds keep ~/.android.
            System.getenv("RECORDER_KEYSTORE")?.let { storeFile = file(it) }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
