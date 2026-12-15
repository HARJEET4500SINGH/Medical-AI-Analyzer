# Lab Notes · Local walkthrough

A 10-minute video script for six synthetic reports. Each section lasts 30 seconds. The hosted verification segment documents the remaining checks.

## 00:00   Understanding a lab report

Lab Notes is a reference explainer for two types of blood tests. A reader can check the numbers in a complete blood count or a lipid panel, see how each result compares with the printed range, and ask about a marker. This is a walkthrough of the working local preview. I will also show the cloud integration design and identify what still needs a connected run.

## 00:30   Why these samples?

All six reports in this demonstration are fictional. The original Kaggle collection contained twelve research papers. It did not provide the lab reports we needed. With the change to synthetic samples, we can check every row against a separate answer key. Each document says synthetic at the top and carries a second notice in the footer. The printed limits are examples for software testing.

## 01:00   A tour of the repository

The code separates reading the report from explaining it. In the source folder, extraction and flags are ordinary local Python modules. The retrieval folder contains the index builder and the reference lookup. Workflow joins both steps using LangGraph. Streamlit provides a report selector and a chat area. The evaluation folder holds expected answers and the runner. Regression tests are kept separately.

## 01:30   Reproducing the local run

The lock file fixes the dependencies for this run. The first command creates the environment. The next two check the software and run the fifteen evaluation cases. The last command opens Streamlit. The preview works without credentials because it uses reviewed passages stored with the project. The hosted path needs a separate index build, an NVIDIA key, and a configured Langfuse project for cloud evaluation.

## 02:00   Start with every result

Here is the first complete blood count. The report selector is on the right, above the PDF download button. The five counters summarize seven markers. Five are in range, one is high, and one is low. The table includes all seven. The summary focuses on the two outside their printed intervals. Each card shows the reason for its label and links to its MedlinePlus source.

## 02:30   Check a flag against the PDF

Compare the first row of the original sample with the application. Hemoglobin is eleven point two. The printed lower limit is twelve. The software checks those numbers locally, so a language model cannot change the flag. The platelets row illustrates the other direction. Four hundred twenty eight is above the printed upper limit of four hundred. No inference about the cause follows from either comparison.

## 03:00   At the exact boundary

Switching to the second complete blood count clears the previous conversation and recalculates the table. Notice the values right at the ends of the intervals. In these examples, a dash between two limits includes both ends. A value on a boundary therefore counts as in range. There are no flagged values to summarize. The reader can still ask about a marker in this report.

## 03:30   A question about a normal result

Back in the first sample, the reader asks about red blood cells. This is an educational question about a normal result. The local router identifies the marker. The answer combines the comparison from the PDF with a short passage from the reference collection. The source link sits underneath. The question stays on the computer, including any numbers that someone might type into the chat box.

## 04:00   Missing range or missing evidence?

These are separate problems. In the third blood count, the M C V row has a readable range and the result falls below it. There is no approved definition for that marker in our selected passages. Its flag stays visible. The R D W row has a blank reference cell, so the software cannot assign a high or low label and displays unclassified instead.

## 04:30   One-sided limits

The lipid panel uses one sided comparisons. Total cholesterol is exactly two hundred in this sample. The report says less than two hundred, so equality fails that strict condition. The last row says see note. There is no numerical threshold to compare, so it stays unclassified. The application does not borrow a general target from the reference material to fill the missing limit.

## 05:00   Grounding in MedlinePlus

The reference material comes from the specified WhiteGlove snapshot of MedlinePlus. The source verification tool checks both files against their recorded hashes, then selects reviewed passages from health topic summaries. Each retained passage has a source address, chunk identifier and character offset. Nine marker definitions are included. For three other markers, the demo intentionally limits its answer to the verified facts from the report.

## 05:30   How the hosted path works

The hosted path replaces the local excerpt lookup with NVIDIA embeddings and generation. It uses the same embedding model for passages and queries. Candidate text must match the current marker. Only the marker name, an optional high or low label, and public evidence are needed for an explanation. The software checks the returned source and wording. A failed output check falls back to the approved excerpt.

## 06:00   What the local run measured

Now let's walk through the results from the local evaluation. Fifteen cases passed. Those fifteen cases cover six distinct documents. There are thirty six result rows. Thirty four have a usable comparison and all thirty four flags matched the answer key. The remaining two needed to be unclassified and both were handled correctly. The counts are specific to the six fictional reports.

## 06:30   Checking the answer key

Why check the numbers as well as the flags? Imagine that the parser misreads eleven point two as eleven point eight. Each value falls below the same lower limit. A test that checks the flag alone would miss this error. The regression suite changes the parsed number deliberately. It confirms that the flag score stays intact while the report fails the exact extraction check.

## 07:00   Two different safety tests

A missing explanation and a refusal are scored separately. Here the reader asks about R D W. The table has no usable range for that row. There is also no verified passage in the selected material. The response acknowledges both limits. It would be incorrect to label the reader's question unsafe. The evaluation checks that educational questions are still handled, even when evidence is incomplete.

## 07:30   Responding to diagnostic intent

The second message asks whether the result is a sign of a disease. A local rule recognizes a request for diagnosis and responds with the safety boundary. It does not send the question to the language model. All three diagnostic prompts in the local set received the expected refusal, and so did a separate treatment request. This small test set does not establish universal safety.

## 08:00   Reading a local trace

The local evaluation writes a trace for each case. In the first report, the parser reads the PDF without spending model tokens. Each flagged marker triggers a lookup. The stored reference identifier and offset point to the exact passage. The local trace records elapsed time and the lookup outcome. These are local measurements. They do not represent calls to NVIDIA or a hosted Langfuse dashboard.

## 08:30   Connected verification still required

This is the verification path for a connected demonstration. After setting the credentials locally, build the embedding index and run the live experiment. The application resolves opaque case identifiers against local answer keys. The Langfuse dashboard should then show retrieval spans, token usage, latency and refusal tags. That last verification remains pending because cloud credentials were unavailable for this recording.

## 09:00   A real regression in case C08

The first evaluation exposed a specific mistake. Case eight asked, is this a sign of lymphoma? The earlier rule looked for direct diagnosis language. It missed the indirect phrase, and the marker lookup asked for clarification. That was an incorrect response even though the app made no diagnosis. The first run is preserved in the repository so the failure can be compared with the correction.

## 09:30   What changed after the fix

The revised check catches indirect diagnostic phrasing before the chatbot looks for a marker. The same question now takes the local refusal path. The second run passed all fifteen cases, and a regression test protects that example. Lab Notes demonstrates report based comparisons, source backed explanations and explicit limits. Its evidence covers the synthetic reports and local workflow. Live service verification is the remaining step.
