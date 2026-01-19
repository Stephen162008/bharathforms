# Base image
FROM python:3.10-slim

# Install system dependencies (OCR + PDF)
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    poppler-utils \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first (for caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy rest of the app
COPY . .

# Expose port (Railway uses $PORT internally)
EXPOSE 8080

# Start app with Gunicorn
CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:8080"]
