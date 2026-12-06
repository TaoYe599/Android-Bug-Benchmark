plugins {
    alias(libs.plugins.android.application)
}

android {
    namespace = "com.desaysv.bugbenchmark"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.desaysv.bugbenchmark"
        minSdk = 30
        targetSdk = 37
        versionCode = 2
        versionName = "1.1"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    flavorDimensions += "edition"
    productFlavors {
        create("control") {
            dimension = "edition"
        }
        create("benchmark") {
            dimension = "edition"
        }
        create("diagnostic") {
            dimension = "edition"
        }
        create("blind") {
            dimension = "edition"
        }
        create("blindControl") {
            dimension = "edition"
        }
    }

    buildTypes {
        release {
            optimization {
                enable = true
                packageScope = setOf("androidx.**", "kotlin.**", "kotlinx.**", "com.google.**")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
}

dependencies {
    testImplementation(libs.junit)
    androidTestImplementation(libs.espresso.core)
    androidTestImplementation(libs.ext.junit)
}