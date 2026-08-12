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

    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
