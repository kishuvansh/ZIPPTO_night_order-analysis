## **Overview**

Zippto, a 10-minute grocery app, launched midnight-to-4 AM delivery in 4 cities 8 weeks ago, and waived the delivery fee for a random half of users. The CFO thinks nights burn cash. Growth says they build a habit. Settle it with data.

## **You get**

About 300,000 orders over 16 weeks (orders, items, customers, stores, riders, promos, experiment assignment) with real-world mess, a cost sheet (rider cost per order by hour, night store costs, packaging), and 12 business questions.

## **Submit**

Dataset: [https\://github.com/neeraj0786/aiopen-r2-datasets/releases/download/v1/zippto\_night\_owl\_v1.zip](https://github.com/neeraj0786/aiopen-r2-datasets/releases/download/v1/zippto_night_owl_v1.zip)

Your repo must be public on GitHub, created after the brief unlocks. The report doc must be a public link (a PDF in your repo, a public Google Doc, or similar).

A report doc, a live dashboard link (Power BI, Looker Studio, Metabase, Tableau Public or Streamlit), and your SQL or notebook in a repo.

## **Core requirements**

Mandatory

* M1 Data quality: every issue, rows affected and the fix (duplicates, city spellings, UTC and IST mixed, which matters for a midnight window, refunds as negative rows, test orders), with counts before and after.  
* M2 Unit economics: contribution margin per order (GMV → net revenue after discounts → minus rider, packaging and store costs) by hour band and city. Are night orders margin-positive?  
* M3 The 12 questions: answers with their queries, in the answer table.  
* M4 Experiment readout: free delivery versus control. Check the randomisation, measure the effect on conversion, frequency, AOV and margin, with significance and confidence intervals, and check for a novelty effect over the weeks.  
* M5 Dashboard: orders, GMV, AOV, margin per order, repeat rate, on-time %, filtered by city, hour band, week and experiment group, with drill-down.  
* M6 CFO memo (1 page): the decision, 3 pieces of evidence and the risks.  
* M7 AI judgment: where AI helped, how you checked it, and one place it was wrong.

## **Bonus**

Do night users order more during the day too? A 4-week night demand forecast. An "ask the data" chat.

## **Evaluation checklist**

| Area | What we look for | Points |
| :---- | :---- | :---- |
| Data quality | Finds the planted issues, fixes them correctly | 12 |
| Unit economics | Correct margin build-up, right conclusion | 18 |
| 12 questions | Checked against our answer key | 20 |
| Experiment analysis | Sound method, honest uncertainty | 20 |
| Dashboard | Correct numbers, useful filters | 12 |
| CFO memo | Clear decision backed by evidence | 10 |
| AI judgment | Specific and honest | 8 |
| Bonus | Any bonus analysis | \+30 |

Walkthrough will ask about: a cleaning decision, how you computed margin, and whether the experiment result could be wrong.

