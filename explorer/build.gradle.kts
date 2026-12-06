plugins {
    // AGP is already on the root build classpath through :app.
    id("com.android.test")
}

// AGP 9's public TestExtension has targetProjectPath but no targetVariant setter.
// Matching the requested flavor and build type selects :app's tested variant.
val requestedTargetVariant = providers.gradleProperty("targetVariant")
val targetVariant = requestedTargetVariant.getOrElse("benchmarkDebug")
val targetVariantPattern = Regex("([A-Za-z][A-Za-z0-9]*)Debug")
val targetFlavor = targetVariantPattern.matchEntire(targetVariant)?.groupValues?.get(1)
    ?: throw GradleException("-PtargetVariant must be a flavor followed by Debug (default: benchmarkDebug)")

android {
    namespace = "com.desaysv.bugbenchmark.explorer"
    compileSdk {
        version = release(37)
    }

    targetProjectPath = ":app"

    defaultConfig {
        minSdk = 30
        targetSdk = 37
        testApplicationId = "com.desaysv.bugbenchmark.explorer.test"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    flavorDimensions += "edition"
    productFlavors {
        create(targetFlavor) {
            dimension = "edition"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
}

java {
    toolchain {
        languageVersion.set(JavaLanguageVersion.of(27))
    }
}

dependencies {
    implementation(libs.ext.junit)
    implementation(libs.test.runner)
}
