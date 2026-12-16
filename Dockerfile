
# CPU-only container for a Hugging Face Docker Space (port 7860).
# Python is pinned to 3.12.10 because the interpreter version is part of the hashed receipt
# (deterministic.versions); the reference Linux receipt 6a2bf529...2b58 was produced on 3.12.10.
FROM python:3.12.10-slim
RUN useradd -m -u 1000 user
# BuildKit creates WORKDIR as root; pre-create it owned by uid 1000 so the build-time run can write runs/.
RUN mkdir -p /home/user/app && chown -R user:user /home/user
WORKDIR /home/user/app
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu \
 && pip install --no-cache-dir numpy==2.5.5 netCDF4==1.7.5.1.post1 cftime==1.6.6.1 fastapi==0.168.1 uvicorn==0.57.0 pytest==9.2.0 tzdata==2026.6 certifi==2026.11.20
COPY --chown=user . .
USER user
# Public deployment: the live lane withholds values from sources with redistribute != yes (see README_LIVE.md).
ENV YARQA_PUBLIC=1
# Build the receipt bundle from the pinned Argo files at image build time (same pipeline as run_demo.sh).
RUN python -m yarqa_demo.pipeline run --out runs/main && LIVE_OFFLINE=1 python -m pytest -q tests
EXPOSE 7860
CMD ["python", "-m", "uvicorn", "webui.app:app", "--host", "0.0.0.0", "--port", "7860"]