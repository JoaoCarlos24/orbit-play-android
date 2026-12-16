// Orbit Play for Android: the app's interface (app/web) and local service (app/orbit_play),
// unchanged, inside a WebView and an embedded Python (Chaquopy). See ../README.md.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
    id("org.jetbrains.kotlin.plugin.parcelize")
}

val repo = rootDir.parentFile
val version = repo.resolve("VERSION").readText().trim()
val generated = layout.buildDirectory.dir("generated/orbit")
// The streaming engine: chiaki-ng (third-party/chiaki-ng, AGPL-3.0), its Android JNI layer and
// MediaCodec decoder; native dependencies are prepared by android/prepare-native.sh.
// The APK build number: the N in OrbitPlay-android-buildN.apk, written to the log at start.
val orbitBuild = 24
val chiaki = rootDir.resolve("third-party/chiaki-ng")
val deps = rootDir.resolve("build/native-deps")

android {
    namespace = "io.github.joaocarlos24.orbitplay"
    compileSdk = 35
    ndkVersion = "28.2.13676358"
    defaultConfig {
        applicationId = "io.github.joaocarlos24.orbitplay"
        minSdk = 26
        targetSdk = 35
        versionCode = 800 + orbitBuild
        versionName = versionName()
        ndk { abiFilters += listOf("arm64-v8a") }
        buildConfigField("String", "ORBIT_VERSION", "\"$version\"")
        buildConfigField("int", "ORBIT_BUILD", "$orbitBuild")
        externalNativeBuild {
            cmake {
                arguments += listOf(
                    "-DORBIT_CHIAKI_DIR=$chiaki", "-DORBIT_OPUS_DIR=${deps}/opus",
                    "-DCHIAKI_ENABLE_TESTS=OFF", "-DCHIAKI_ENABLE_CLI=OFF", "-DCHIAKI_ENABLE_GUI=OFF",
                    "-DCHIAKI_ENABLE_SETSU=OFF", "-DCHIAKI_ENABLE_ANDROID=ON", "-DCHIAKI_ENABLE_FFMPEG_DECODER=OFF",
                    "-DCHIAKI_ENABLE_PI_DECODER=OFF", "-DCHIAKI_LIB_ENABLE_OPUS=OFF",
                    "-DCHIAKI_ENABLE_STEAM_SHORTCUT=OFF", "-DCHIAKI_ENABLE_STEAMDECK_NATIVE=OFF",
                    "-DCHIAKI_LIB_OPENSSL_EXTERNAL_PROJECT=OFF", "-DOPENSSL_ROOT_DIR=${deps}/openssl-arm64",
                    "-DOPENSSL_USE_STATIC_LIBS=ON", "-DOPENSSL_INCLUDE_DIR=${deps}/openssl-arm64/include",
                    "-DOPENSSL_CRYPTO_LIBRARY=${deps}/openssl-arm64/lib/libcrypto.a", "-DOPENSSL_SSL_LIBRARY=${deps}/openssl-arm64/lib/libssl.a",
                    "-DCHIAKI_LIB_JSONC_EXTERNAL_PROJECT=ON", "-DFETCHCONTENT_SOURCE_DIR_JSON-C=${deps}/json-c",
                    "-DCHIAKI_LIB_MINIUPNPC_EXTERNAL_PROJECT=ON", "-DFETCHCONTENT_SOURCE_DIR_MINIUPNPC=${deps}/miniupnp",
                    "-DANDROID_STL=c++_shared", "-DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON",
                    "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384 -Wl,-z,common-page-size=16384")
                targets += "chiaki-jni"
            }
        }
    }
    buildFeatures { buildConfig = true; prefab = true }
    externalNativeBuild { cmake { path = rootDir.resolve("native/CMakeLists.txt"); version = "3.22.1" } }
    buildTypes {
        release {
            isMinifyEnabled = false
            // A personal build: signed with the debug key until a release key is set up.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    sourceSets["main"].assets.srcDir(generated.map { it.dir("assets") })
    // Orbit Link's node (android/build-link-node.sh), run by the service to play away from home.
    sourceSets["main"].jniLibs.srcDir(rootDir.resolve("build/jniLibs"))
    packaging { jniLibs { useLegacyPackaging = true } }
    // chiaki-ng's Kotlin side of its JNI library (package com.metallic.chiaki.lib).
    sourceSets["main"].java.srcDir(chiaki.resolve("android/app/src/main/java/com/metallic/chiaki/lib"))
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17); freeCompilerArgs.add("-opt-in=kotlin.ExperimentalUnsignedTypes") } }

dependencies { implementation("com.google.oboe:oboe:1.10.0") }

chaquopy {
    defaultConfig {
        version = "3.13"
        buildPython(System.getenv("ORBIT_BUILD_PYTHON") ?: "python3.13")
    }
    sourceSets { getByName("main") { srcDir(generated.map { it.dir("python") }) } }
}

// The service's package, as it is in the repository.
val orbitPython by tasks.registering(Sync::class) {
    from(repo.resolve("app/orbit_play")) { into("orbit_play"); exclude("**/__pycache__/**") }
    into(generated.map { it.dir("python") })
}
// What the service reads beside its package: the interface, the catalogues and the PS5 helper
// (android/fetch-helper.sh downloads the release's own and checks it).
val orbitAssets by tasks.registering(Sync::class) {
    from(repo.resolve("app/web")) { into("orbit/web") }
    from(repo.resolve("i18n")) { into("orbit/i18n") }
    from(repo.resolve("VERSION")) { into("orbit") }
    from(rootDir.resolve("build/helper")) { into("orbit/resources") }
    into(generated.map { it.dir("assets") })
    doLast {
        val stamp = generated.get().file("assets/orbit/STAMP").asFile
        stamp.writeText(versionName() + "\n" + System.currentTimeMillis())
    }
}
fun versionName() = "$version-android.$orbitBuild"
tasks.named("preBuild") { dependsOn(orbitPython, orbitAssets) }
tasks.matching { it.name.contains("Python", ignoreCase = true) && it.name != "orbitPython" }
    .configureEach { dependsOn(orbitPython) }
