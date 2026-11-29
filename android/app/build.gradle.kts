// Orbit Play for Android: the app's interface (app/web) and local service (app/orbit_play),
// unchanged, inside a WebView and an embedded Python (Chaquopy). See ../README.md.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

val repo = rootDir.parentFile
val version = repo.resolve("VERSION").readText().trim()
val generated = layout.buildDirectory.dir("generated/orbit")

android {
    namespace = "io.github.joaocarlos24.orbitplay"
    compileSdk = 35
    defaultConfig {
        applicationId = "io.github.joaocarlos24.orbitplay"
        minSdk = 26
        targetSdk = 35
        versionCode = 801
        versionName = "$version-android.1"
        ndk { abiFilters += listOf("arm64-v8a") }
        buildConfigField("String", "ORBIT_VERSION", "\"$version\"")
    }
    buildFeatures { buildConfig = true }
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
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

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
fun versionName() = "$version-android.1"
tasks.named("preBuild") { dependsOn(orbitPython, orbitAssets) }
tasks.matching { it.name.contains("Python", ignoreCase = true) && it.name != "orbitPython" }
    .configureEach { dependsOn(orbitPython) }
