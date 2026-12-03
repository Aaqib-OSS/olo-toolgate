# Gradle Build

## Purpose

OLO ToolGate uses Gradle Kotlin DSL for Java modules.

## Java Modules

```text
:contracts-java
:control-plane
```

## Requirements

- Java 21.
- No global Gradle installation is required when using `./gradlew`.

Pinned Gradle:

```text
9.7.1
```

## Commands

```bash
./gradlew projects
./gradlew javaCheck
./gradlew build
./gradlew :contracts-java:build
./gradlew :contracts-java:publishToMavenLocal
```

Sonar analysis is an explicit invocation:

```bash
./gradlew --no-configuration-cache sonar
```

Only that task loads the pinned analysis plugin and its configuration from
`gradle/sonar.gradle.kts`. Normal SDK publication, builds and runtime smoke
fixtures do not resolve the Sonar plugin. The analysis workflow still runs
the same task and controls the required quality gate; plugin or analysis
failures remain failures when analysis is requested. Use `sonar --dry-run`
to inspect task configuration without submitting an analysis.

SDK-only fixture builds use explicitly qualified root tasks and configuration
on demand, for example `./gradlew --configure-on-demand :publishJavaSdkLocally`.
An unqualified task selector can configure unrelated subprojects while looking
for matching tasks. The CI SDK stage also applies
`tools/ci/sdk-isolation.init.gradle` to reject application/analysis plugin
requests; Control and analysis builds retain their own plugins and gates.
The trigger matrix uses `:publishJavaGradleSdkLocally`, which publishes the SDK
libraries, contracts and Gradle plugin without building the unused Maven plugin.
The full `:publishJavaSdkLocally` task and the Gradle/Maven SDK end-to-end gate
still include Maven plugin publication and qualification.
The Java SDK end-to-end and Java example scripts use the same root-qualified
task and isolation guard. Their SDK bootstrap does not need the Control Plane's
Quarkus plugin or its BOM; a transient lookup of that unrelated dependency must
not be addressed by replaying tests or changing the pinned Quarkus version.

## Workspace Contracts

### CI dependency reuse

Java jobs use one shared setup,
[java-dependency-cache](../../.github/actions/java-dependency-cache/action.yml),
for restore and save. Each workflow/job has a separate OS/architecture/JDK 21
cache scope. Keys include dependency declarations, lockfiles, wrapper pins and
the cache implementation. Restore first looks for the same dependency hash,
then the previous entry for that job. Each run attempt saves under a new key:
GitHub cache entries are immutable, so a partial first build must not prevent
later attempts from retaining additional downloads. The save invocation uses
the original restore key, even after build-version stamping. Save mode does not
evaluate `hashFiles()` again: generated Docker files may be unreadable to the
runner, and changed build outputs must not affect the original key. Each save
invocation is best effort as a whole, including composite-action configuration,
so a cache failure cannot overturn successful build/test gates.

Gradle stores completed downloads locally as they arrive. CI saves dependency
files, resolution metadata and the custom wrapper's extracted bootstrap after
the job, including after compilation or test failure. Maven SDK end-to-end
checks also retain their isolated third-party Maven repository. Locally built
OLO artifacts, Maven failure markers, Gradle user settings, init scripts,
credentials and project build outputs are excluded. The Maven SDK test still
publishes and tests the current SDK. Pull requests read caches without writing;
selected development-source overlays do not use this setup, and a selected
source SHA different from the workflow SHA cannot publish these caches.

The trigger SDK producer prepares its existing same-run dependency bundle.
Foundation's Java, examples, Core MCP and license-scan jobs wait for it and
extract only its Gradle dependency/bootstrap archive after restoring their own
cache. They do not seed built SDK outputs. Trigger package matrix jobs retain
their fresh-home, offline checks. The seed covers the producer's dependencies;
other plugins and classpaths can still require downloads in their owning job.

All host and Docker seed imports preserve the job's existing resolution
metadata. Each `metadata-*` directory is an opaque binary store: a seed can
initialize an absent directory, but cannot overlay indexes or descriptors into
an existing one. Artifact files and the extracted Gradle bootstrap are copied
only when missing. This keeps previously resolved modules usable and allows
each job's cache to accumulate successful downloads, including when a later
dependency, compilation or test step fails. A partial cache can still need
network access, but importing a smaller seed does not reset its progress.
`tools/ci/gradle_cache_seed.py` applies this policy to host imports and Docker
snapshot staging; the BuildKit restore step follows the same rule for its mount.

The license audit reads release POMs already present in the prepared Gradle
cache. Other successful POM downloads, including parent POMs, are parsed and
atomically persisted immediately under `.dev/dependency-metadata/maven/`.
Later audits re-evaluate license policy against those POMs. HTTP errors and
malformed XML are not cached; mutable SNAPSHOT POMs are fetched anew. A missing
POM or an unacceptable license remains a failed check.

Quickstart, Control and manual image-build jobs also export and restore the
Control Dockerfile's `/root/.gradle` BuildKit cache mount through
`tools/ci/docker_gradle_cache.py`. Host Gradle caches alone do not persist that
mount across hosted runners. The transfer uses the production builder's pinned
base image and forces its copy step to execute; dependency cache contents do
not invalidate Docker layers. Only dependency metadata/files and the custom
bootstrap are exported. Cache transfer/storage failures are best effort and do
not change build/test results; the required same-run seed remains mandatory.

Quickstart also publishes its exported downloads as a same-run tar artifact.
Control imports that snapshot into its host Gradle home and Docker cache mount
before the production build. Gateway imports it into its host Gradle home before
the Java SDK bootstrap used by its runtime fixtures, and retains its own job
cache afterward. This lets these jobs reuse the plugin metadata and Jackson
dependencies already fetched during Quickstart even when their own job caches
are cold. The tar preserves executable bootstrap permissions. Snapshot transfer
is best effort; unavailable snapshots leave the ordinary dependency resolution
and its failures visible. Application images and locally published SDK outputs
are not supplied by this dependency snapshot.

LangChain's package builder uses the separate BuildKit mount ID
`toolgate-langchain-gradle`. Its image job restores Quickstart's dependency seed
and its own previous job cache into that exact mount, then saves completed
downloads even after package preparation fails. The common action's
`docker-cache-id` input selects named mounts; omitting it selects the Control
Dockerfile's default mount. Host caches and a different Docker mount do not
populate the LangChain builder's dependency cache.

GitHub cache uploads happen during explicit save steps, not after each network
request. A cancelled job or lost runner can lose its new downloads. Cold caches,
new dependencies, eviction and upstream rate limits can still fail a build.
Eliminating direct Central requests for cache misses requires an operated
repository proxy; these workflows do not provision one. Hosted cache restore,
artifact handoff and real Docker transfer require qualification in GitHub CI;
local configuration/unit checks alone do not establish that qualification.

Run the shared setup regressions with
`python -m unittest discover -s tests/ci -p test_java_dependency_cache.py -v`.
To exercise real Docker restore/export, including a second export after new
downloads, run this opt-in check with Docker available:

```bash
TOOLGATE_DOCKER_CACHE_TEST=1 python -m unittest discover -s tests/ci -p test_docker_gradle_cache.py -v
```

It uses a separate cache-mount ID and the production builder image; it does not
build or qualify the application images.

To verify incremental reuse with the actual pinned Gradle, set `GRADLE` to its
installed executable and run:

```bash
TOOLGATE_GRADLE_CACHE_TEST=1 GRADLE=/path/to/gradle-9.7.1/bin/gradle python -m unittest discover -s tests/ci -p test_gradle_cache_seed_integration.py -v
```

This test uses a local Maven HTTP fixture. It requires zero repository requests
after importing a smaller seed into a warm cache, then verifies that a new
download survives a later HTTP 429 failure and a subsequent cache restore.
It does not contact Maven Central or qualify application behavior.

### Maven Central resolution recovery

`tools/ci/gradle_build.py` provides the shared recovery used by image builds,
trigger SDK/package checks, Core MCP Java builds, foundation Java commands
and the Java SDK/example bootstrap scripts.
Each foundation command retains its own directory under `build/ci/gradle/`.
The SDK and example bootstraps use `java-sdk-bootstrap` and
`java-examples-bootstrap` there; the examples job retains these diagnostic logs
even when SDK preparation fails. Test execution remains outside this bootstrap
retry.
The runner permits three attempts
total, with 5- and 15-second delays. Verified false-negative metadata retries
use `--refresh-dependencies`; HTTP 429 retries preserve the existing cache to
avoid adding revalidation traffic while Central is throttling the runner.
Only dependency-resolution HTTP 429 responses from Maven Central, or missing
metadata whose exact coordinates are independently verified in Central POMs,
qualify. A missing Gradle plugin marker is checked at the configured official
Gradle Plugin Portal: the marker must match the requested plugin ID and version
exactly. Every reported missing coordinate must be verified (at most sixteen).
The POM's artifact, group and version must match; unavailable or invalid metadata
leaves the build failed. No version, lockfile or repository is changed.

Classpath failures before Java compilation or SDK example execution can recover.
Failed test tasks, compiler diagnostics, unrelated failed tasks and exhausted
retries remain failures. Each attempt is retained as `gradle-<attempt>.log` in
the caller's log directory. Core MCP keeps these logs beside its output directory,
outside the packages copied into runtime images. A retry is build recovery;
successful compilation, tests and package validation are still required.
Offline builds fail immediately without metadata probes or retries. The trigger
matrix [prepares and shares its dependency cache](../../tools/triggers/README.md#shared-sdk-preparation)
once per run, then requires offline package checks.

Default:

```bash
./gradlew :control-plane:build
```

uses:

```text
project(":contracts-java")
```

## Simulate Split Repository

First publish contracts locally:

```bash
./gradlew :contracts-java:publishToMavenLocal
```

Then:

```bash
./gradlew \
  -PusePublishedContracts=true \
  -PcontractsVersion=0.1.0-SNAPSHOT \
  :control-plane:build \
```

The Java modules then resolve:

```text
io.github.olo-labs:toolgate-contracts:0.1.0-SNAPSHOT
```

from Maven Local instead of the workspace project.

This test proves that repository separation will not require Java source import changes.

## Java coverage and SonarLint

JaCoCo 0.8.16 is applied to every Java module in the root Gradle build.
Running a module's `test` task also generates its coverage report. Run all
Java checks with `./gradlew javaCheck`, or one module with
`./gradlew :contracts-java:jacocoTestReport` (use `gradlew.bat` on Windows).
Reports are written inside each module at
`build/reports/jacoco/test/html/index.html` and
`build/reports/jacoco/test/jacocoTestReport.xml`.
No minimum coverage threshold is enforced.

The Java protocol suite consumes open SSE responses on dedicated reader threads,
including when HTTP headers arrive before its completion callback is attached.
Closing the test server must terminate those readers within five seconds. Its
Finite-response HTTP requests and raw socket reads have deadlines; CI bounds each protocol
test/lifecycle method to one minute and emits started-test names and timeout
thread dumps. A blocked stream therefore fails the component gate without
waiting for the foundation job's outer timeout.

For editor analysis, install the recommended `SonarSource.sonarlint-vscode`
extension from VS Code's Extensions panel. SonarLint is now named SonarQube
for IDE. In IntelliJ IDEA, install SonarQube for IDE from the plugin marketplace.
Local analysis does not require a Sonar server. Connected mode can be configured
in the IDE when a server and project are available; do not commit access tokens.

## Wrapper Bootstrap

The initial repository uses a checksum-verifying bootstrap script because the architecture scaffold was created before a generated wrapper JAR was available.

Maintainers should replace it with Gradle's standard generated wrapper files as soon as possible and commit the official `gradle-wrapper.jar` after verifying its published SHA-256 checksum.

## PR and main baseline reports

The `Coverage and Sonar summary` workflow runs on every pull request and push
 to `main`. Its job summary lists per-module and total Java line/branch coverage,
scanner status, and a link to Sonar results when available. HTML/XML reports are
available in the `java-coverage-and-sonar` artifact. Failures are visible but
non-blocking; no coverage threshold or Sonar quality gate is enforced.

In GitHub Settings > Secrets and variables > Actions, add:

- Secret `SONAR_TOKEN`: an analysis token for your Sonar project.
- Variable `SONAR_HOST_URL`: your Sonar server URL or Cloud endpoint.
- Variable `SONAR_PROJECT_KEY`: the project key from Sonar.
- Variable `SONAR_ORGANIZATION`: your organization key, for SonarQube Cloud.

Sonar analysis is skipped until credentials/configuration are supplied, and on
fork PRs without secrets. JaCoCo reporting still runs. Configure Sonar's GitHub
integration to see server-side findings on the PR. SonarLint remains the IDE
extension; CI uses SonarScanner for Gradle. This workflow covers Java modules
included in the root build, not independent example builds or Rust/TypeScript.

## Coverage baseline scope

The reporting workflow collects Java (JaCoCo), Rust (cargo-llvm-cov), Python
(coverage.py), UI TypeScript (Vitest), and Node/contract code (c8). Its Java
runner reuses the isolated PostgreSQL fixture and cleans it up even on failure.
The root Java report includes compiled classes from modules without tests;
Python, UI and c8 source includes retain unexecuted files in their denominators.
Collectors continue independently; missing or failed collection is explicitly
incomplete and must not be read as 100% or as a trustworthy whole-repo total.

Download `java-coverage-and-sonar` for reports and `source-inventory.json`.
The Actions summary lists collector status, module completeness and exclusions.
Independent example builds and unsupported shell/probe languages are named
measurement gaps. Tests, fixtures, frozen probe evidence, generated output and
TypeScript declarations are excluded; documentation/configuration are outside
executable coverage. Production/generated contracts that are compiled as part
of Java remain in that report; exclusions never blanket-remove contract code.

Sonar receives Java XML, Python XML and JS/Rust LCOV. It may still analyze
partial results if a collector fails; review the workflow completeness summary.
Sonar source scope explicitly includes the non-Java production trees alongside
the Java subprojects. Paths are rooted at the repository checkout. No new
coverage threshold is enforced; the existing narrow UI check remains unchanged.
