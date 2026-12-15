allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val sharedBuildDir = rootProject.layout.buildDirectory.dir("../../build").get()
rootProject.layout.buildDirectory.value(sharedBuildDir)
val sharedBuildDrive =
    sharedBuildDir.asFile
        .toPath()
        .root
        ?.toString()
        ?.uppercase()

subprojects {
    val projectDrive =
        project.projectDir
            .toPath()
            .root
            ?.toString()
            ?.uppercase()

    if (projectDrive == sharedBuildDrive) {
        project.layout.buildDirectory.value(sharedBuildDir.dir(project.name))
    }

    // AGP 9 checkAarMetadata'yi eklenti modullerinde de calistiriyor; passkeys_doctor
    // (compileSdk 35) bagimliliklarinin istedigi 36'nin altinda kaliyor.
    // ponytail: eklentiler compileSdk >= 36'ya gecince bu blogu kaldir.
    plugins.withId("com.android.library") {
        extensions.configure<com.android.build.api.variant.LibraryAndroidComponentsExtension> {
            finalizeDsl { if ((it.compileSdk ?: 0) < 36) it.compileSdk = 36 }
        }
    }

    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
