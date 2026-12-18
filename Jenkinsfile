// Lints and tests the status matrix glue, then builds the pilot-status-matrix image and pushes it
// to registry:5000. It pins the image nowhere.
//
// Controller config:
//   - Job: PilotStatusMatrix
//   - SCM: pvginkel/PilotStatusMatrix, branch main
//   - Script Path: Jenkinsfile

library identifier: 'JenkinsPipelineUtils', changelog: false

pipeline {
    agent {
        kubernetes {
            inheritFrom 'jenkins-agent kaniko'
            yamlMergeStrategy merge()
            // python runs the image this environment's `python` tool runs (.kubecoder/config.yaml),
            // as the uid the environment runs it as, so the lint and the suite here are
            // `kc project lint` and `test` there.
            yaml podYaml(images: [
                [image: 'registry:5000/kube-coder-python-toolchain:latest', name: 'python',
                    runAsUser: 1000],
            ])
        }
    }

    options {
        disableConcurrentBuilds(abortPrevious: true)
        skipDefaultCheckout()
        timeout(time: 60, unit: 'MINUTES')
        timestamps()
    }

    triggers {
        githubPush()
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Lint') {
            steps {
                container('python') {
                    sh 'uv sync --locked'
                    sh 'uv run --no-sync ruff check .'
                    sh 'uv run --no-sync ruff format --check .'
                }
            }
        }

        stage('Test') {
            steps {
                container('python') {
                    sh 'uv run --no-sync pytest'
                }
            }
        }

        // The context is the repository's root, and its .dockerignore keeps it to what the image
        // copies, so the environment and the caches the gates left in the checkout stay out.
        stage('Build pilot-status-matrix image') {
            steps {
                container('kaniko') {
                    script {
                        helmCharts.kaniko2(destinations: [
                            "registry:5000/pilot-status-matrix:${currentBuild.number}",
                            'registry:5000/pilot-status-matrix:latest',
                        ])
                    }
                }
            }
        }
    }
}
