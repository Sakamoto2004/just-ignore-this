## Setup

### 1. Prerequisites

* Python 3.12+ (or Docker)
* An OpenAI API key and an existing Vector Store ID

### 2. Environment Variables

Export the following variables in your shell:

```bash
export OPENAI_API_KEY="your-openai-api-key"
export OPENAI_VECTOR_STORE_ID="vs_your_vector_store_id"
```

### 3. Install Dependencies (Local Python)

```bash
pip install -r requirements.txt
```

## How to Run Locally

```bash
# Build the image
docker build -t scraper .

# Run scraper + Vector Store sync with persistent state
mkdir -p articles_md
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e OPENAI_API_KEY="$OPENAI_API_KEY" \
  -e OPENAI_VECTOR_STORE_ID="$OPENAI_VECTOR_STORE_ID" \
  -v "$(pwd)/articles_md:/app/articles_md" \
  scraper --upload-vector-store
```

## Daily Job & Logs

This scraper is deployed on **Railway**.

* **First run:** [First run](https://github.com/Sakamoto2004/just-ignore-this/blob/main/first_run.txt) 
* **Second run:** [Second run](https://github.com/Sakamoto2004/just-ignore-this/blob/main/second_run.txt) 

## Sample Assistant Response

Below is a screenshot of the assistant answering a sample question (*"how do I use the tableau app?"*):

![Assistant answering sample question](https://github.com/Sakamoto2004/just-ignore-this/blob/main/res/Screenshot%20from%202026-12-26%2019-22-03.png) 
