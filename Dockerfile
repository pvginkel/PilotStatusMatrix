# The pilot-status-matrix image: the glue, one process, `python -m
# pilot_status_matrix`, on the settings in its environment. It listens on no
# port.

# The build and runtime images the estate's Python services are built on
# (DockerImages, modern-app-backend-build and modern-app-backend): one Python in
# both, uv, and tini.
FROM registry:5000/modern-app-backend-build AS build

# The environment is built where the runtime image holds it: its scripts name
# their interpreter by that path.
ENV UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /src

COPY pyproject.toml uv.lock ./

RUN uv sync --locked --no-dev --no-install-project

COPY src ./src

# --no-editable: the glue is installed whole into the environment, where an
# editable install links back into /src, which the runtime image does not hold.
RUN uv sync --locked --no-dev --no-editable

FROM registry:5000/modern-app-backend

WORKDIR /app

COPY --from=build /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:${PATH}"

# The glue writes no file and binds no port, so it needs nothing of root.
USER 1000:1000

# Fails the build where the image, as that user, cannot load the process: a
# package left out of the environment, or linked into the build stage's tree.
RUN python -c "import pilot_status_matrix.__main__"

ENTRYPOINT ["tini", "--"]

CMD ["python", "-m", "pilot_status_matrix"]
