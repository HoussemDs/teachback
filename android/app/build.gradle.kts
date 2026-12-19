plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "app.teachback"
    compileSdk = 35
    defaultConfig {
        applicationId = "app.teachback"
        minSdk = 26
        targetSdk = 35
        versionCode = 3
        versionName = "1.0"
        ndk { abiFilters += listOf("arm64-v8a") }
    }
    buildTypes {
        release { isMinifyEnabled = false; signingConfig = signingConfigs.getByName("debug") }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging { jniLibs { useLegacyPackaging = true } }
}

chaquopy {
    defaultConfig { version = "3.14"; buildPython("python3") }
}

// Copy the unchanged Python package into the app before every build.
val syncPy = tasks.register<Sync>("syncPy") {
    from("../../teachback") { include("*.py") }
    into("src/main/python/teachback")
}
// The five synthetic sample letters, for "Try an example letter".
val syncSamples = tasks.register<Sync>("syncSamples") {
    from("../../samples") { include("*.txt") }
    into("src/main/assets/samples")
}
tasks.named("preBuild") { dependsOn(syncPy, syncSamples) }

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-ktx:1.9.3")
    implementation("com.google.ai.edge.litertlm:litertlm-android:latest.release")
    implementation("com.google.mlkit:text-recognition:16.0.1")
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
tasks.configureEach { if (name.contains("Python") ) dependsOn(syncPy) }
