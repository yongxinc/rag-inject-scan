# 使用者訪談指南

給訪談者（專案負責人）使用。目標是訪談 10 位潛在使用者。

## 目的

了解開發或維運 RAG 聊天機器人的人：

1. 過去實際上怎麼處理提示注入，或為什麼沒有處理
2. 在哪一步遇到困難，花了多少代價
3. 上線前由誰、依什麼決定「可以上線」

這次訪談**不是**要證明這個工具有用。如果受訪者沒有這個問題，那也是重要的結果。

## 找誰

- 近一年內親手開發、測試或維運過 RAG 系統的人
- 盡量涵蓋不同情境：個人專案、公司內部系統、對外產品、不能連外網的環境
- 避免全部找熟人，熟人傾向說好話

## 訪談原則

- **問過去，不問未來。** 「上次遇到時你怎麼做？」有用，「你會用這種工具嗎？」沒有用。
- **不推銷，不示範產品。** 受訪者問起時，回答「我先聽完你的經驗，最後再說明」。
- 多聽少說。對方停頓時先等幾秒，不要急著補話。
- 聽到「通常」「應該會」時，追問最近一次實際的例子。
- 不要追問公司機密、客戶資料或尚未修補的漏洞細節。對方說到一半時，主動請對方略過。

## 流程（約 30 分鐘）

| 時間 | 內容 |
| --- | --- |
| 3 分鐘 | 說明目的、唸出同意說明，取得口頭或文字同意 |
| 22 分鐘 | 依問題清單訪談 |
| 5 分鐘 | 收尾：補充、可否再聯絡、是否同意公開匿名重點 |

## 事前同意與隱私說明

訪談開始前，把下面這段給受訪者看，並取得明確同意。**沒有同意就不要開始，也不要記錄。**

> 謝謝你願意受訪。開始前先說明：
>
> - 這次訪談是為了了解大家怎麼處理 RAG 系統的安全問題，約 30 分鐘。參加與否都可以，過程中可以跳過任何問題，也可以隨時結束。
> - 我會做文字筆記。**未經你另外同意，不會錄音或錄影。**
> - 原始筆記只有我看得到，存在私人位置，不會放進公開的 repo。**訪談後 90 天內刪除。**
> - 你可以**隨時要求撤回**，不需要理由。我會**立即刪除**你的原始筆記，並從還沒公開的整理內容移除。已經公開的匿名重點，也會從目前的版本移除，但公開 repo 的歷史紀錄可能仍留有舊版。
> - 只有在你同意的情況下，我才會公開去除可識別資訊的重點，不會出現你的姓名、公司、產品名稱或能推測出身分的細節。公開前你可以先看過。
> - 請不要告訴我公司機密、客戶資料或尚未修補的漏洞細節。
>
> 你是否同意：(1) 接受訪談並由我做文字筆記？(2) 之後公開匿名重點？兩項可以分開回答。

English version:

> Thank you for taking the time. Before we start:
>
> - This interview is about how people handle the security of RAG systems. It takes about 30 minutes. Taking part is your choice. You can skip any question or stop at any time.
> - I will take written notes. **I will not record audio or video unless you separately agree.**
> - Only I can see the raw notes. They are kept in a private place, never in the public repository, and **deleted within 90 days of the interview**.
> - You can **withdraw at any time**, without giving a reason. I will **delete your raw notes immediately** and remove your input from any summary that is not yet public. I will also remove published anonymous points from the current version, but the history of a public repository may still contain the old one.
> - I will publish anonymous points only if you agree. They will not include your name, company, product or any detail that could identify you. You can read them before they are published.
> - Please do not share company secrets, customer data or details of vulnerabilities that are not fixed yet.
>
> Do you agree to (1) be interviewed while I take written notes, and (2) have anonymous points published later? You can answer each one separately.

## 問題清單

依對方的回答調整順序。不必全部問完，把握時間深入追問。

**背景**

1. 你最近參與的 RAG 系統是做什麼用的？你負責哪一部分？
2. 它會讀哪些來源的文件？誰可以放文件進去？

**過去的做法**

3. 上一次上線或改版前，你們做了哪些檢查？請帶我走一遍。
4. 有沒有檢查過文件裡藏指令這類問題？最近一次是什麼時候，怎麼做的？
5. 如果沒有：當時有討論過嗎？最後為什麼沒做？
6. 用過哪些工具或自己寫的腳本？現在還在用嗎？為什麼繼續用，或為什麼停掉？

**遇到的問題**

7. 有沒有遇過模型照著文件裡的內容做了不該做的事？後來怎麼發現、怎麼處理的？
8. 那次花了多少時間？影響到誰？
9. 檢查的過程裡，最麻煩的是哪一步？

**決策與限制**

10. 最後由誰決定可以上線？他看什麼資料？
11. 有沒有資料不能離開公司，或環境不能連外網的限制？這怎麼影響你選工具？
12. 過去一年，你們為這類問題花過錢或人力嗎？花在哪裡？

**收尾**

13. 有什麼我沒問到，但你覺得重要的？
14. 還有誰適合聊這個題目？（請對方先取得那個人的同意，再由他們自己聯絡我）

不要問的問題：「你覺得這個點子好嗎？」「你願意付多少錢？」「如果有某功能，你會用嗎？」

## 招募訊息範本

在社群或私訊使用。一次只發給適合的人，不要大量群發，並遵守各社群的規定。

**中文**

> 你好，我在研究開發者怎麼處理 RAG 聊天機器人的安全問題，特別是文件裡藏指令這一類。想請教近一年內實際開發或維運過 RAG 系統的人，聊聊你過去的做法和遇到的困難，約 30 分鐘，線上進行。
>
> 這不是銷售，也不會示範產品。「我們沒處理過」也很有幫助。我只做文字筆記，90 天內刪除，你可以隨時撤回；未經你同意不會公開任何內容。
>
> 有興趣的話，請直接回覆這則訊息。謝謝！

**English**

> Hi, I am researching how developers handle the security of RAG chatbots, especially instructions hidden in documents. I would like to talk with people who have built or run a RAG system in the past year about what you actually did and where it was difficult. It takes about 30 minutes, online.
>
> This is not a sales call and I will not demo a product. "We have not dealt with it" is a useful answer too. I take written notes only, delete them within 90 days, and you can withdraw at any time. Nothing is published without your consent.
>
> If you are interested, just reply to this message. Thank you!

## 紀錄的保存與刪除

- **原始紀錄存在 repo 以外的私人位置**，例如加密的本機資料夾。`.gitignore` 排除了 `docs/interviews/raw/` 與 `interviews-private/`，但那只是防止誤提交的最後一道防線，不是建議的存放位置。
- 用編號（P01、P02……）代替姓名。編號與本人的對照表另外存放，和筆記分開。
- 訪談當天就記下刪除期限（訪談日加 90 天），到期時連同對照表、備份與同步的副本一起刪除。
- **受訪者要求撤回時立即刪除**原始紀錄，並移除整理內容裡相關的部分。
- 使用 AI 工具或雲端服務整理筆記，等於把內容交給第三方。除非受訪者另外同意，否則不要這樣做。

## 訪談之後

把重點填進 [FINDINGS.md](FINDINGS.md)。只寫同意公開的內容，提交前逐項確認那份文件最上方的檢查表。
