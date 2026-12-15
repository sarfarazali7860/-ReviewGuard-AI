# ReviewGuard AI – demo script and viva answers

## 5-minute demo
1. Start: `python app.py`, open http://127.0.0.1:5000. Point out the model status chip ("Model loaded").
2. Home: upload `sample_reviews.csv`, press **Analyze Reviews**.
3. Dashboard: explain each card (reviews extracted, rows, columns, fake/genuine count and %, average rating, sentiment, category) and the 4 charts. Say the numbers come from the real model output.
4. Review details: search a word, filter "Potentially Fake", change sentiment, open a long review ("Show more").
5. Click **Download CSV report**, open it in Excel (show `probability_fake`, `confidence`).
6. **Check one review** tab: type one review and show the probability. Then **Paste reviews** tab: press **Try sample reviews** (12 demo reviews written for testing) or paste 5 to 10 reviews. paste 5 to 10 reviews (one per line) and analyse them. Mention that pasted reviews have no rating, so the rating card shows "—".
7. On the dashboard show the length and common-word charts, download the PDF summary, then analyse a second file and open **Compare**.
8. Toggle dark mode; narrow the window to show the mobile layout.
9. Close with limitations (below).

## Likely questions
* **Which algorithm?** TF-IDF (1-2 word n-grams) + Linear SVM with probability calibration, chosen by 3-fold cross-validated F1 among several models in the notebook.
* **Accuracy?** 91.9% on the held-out test set of this dataset; about 87.8% on categories it had not seen. Not valid for other sites.
* **What does "Fake" mean here?** Computer-generated text from the dataset, not a verified fake by a human.
* **Why no "enter product link"?** Shops offer no suitable official review API, and scraping breaks their terms and meets CAPTCHAs. We chose permitted inputs only: CSV upload and pasted text. The server makes no outgoing requests.
* **What is CSV injection?** Text like `=cmd` run as a formula in Excel. We prefix `'`.
* **Why VADER separately?** Sentiment (positive/negative) is a different question from fake/genuine.
* **Is data stored?** No database; uploads are not saved; results live in memory for 1 hour.
* **Future work:** human-written fake review data, reviewer behaviour features, licensed data sources (a product-link feature becomes possible with one), user accounts, rate limiting, deployment with HTTPS.
