// Maven Central through Google's mirror of it first: Central itself rate-limits shared build hosts.
val central = "https://maven-central.storage-download.googleapis.com/maven2/"
pluginManagement {
    repositories {
        google()
        maven("https://maven-central.storage-download.googleapis.com/maven2/")
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); maven(central); mavenCentral() }
}
rootProject.name = "OrbitPlayAndroid"
include(":app")
