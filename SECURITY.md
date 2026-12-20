# Security policy／安全政策

## Report a vulnerability／通報漏洞

Please use GitHub's private vulnerability reporting: open the [Security tab](https://github.com/yongxinc/rag-inject-scan/security) of this repository and choose **Report a vulnerability**. Only the maintainer can see your report. Please do not open a public issue or discussion.

請使用 GitHub 的私下通報功能：在本 repo 的 [Security 分頁](https://github.com/yongxinc/rag-inject-scan/security)選擇 **Report a vulnerability**。只有維護者看得到內容。請不要開公開的 issue 或討論。

A useful report includes／通報時請附上：

- the version, and how you installed it／版本與安裝方式
- the steps to reproduce the problem／重現步驟
- what an attacker could do with it／攻擊者能做到什麼

Do not include real secrets or anyone's personal data／請不要附上真實的機密或任何人的個人資料。

## Supported versions／支援的版本

| Version／版本 | Supported／支援 |
| --- | --- |
| Latest `0.3.x`／最新的 `0.3.x` | Yes／是 |
| Anything older, and release candidates／更舊的版本與預覽版 | No／否 |

## Response targets／回應時程目標

One person maintains this project. These are **targets, not guarantees**.

本專案由個人維護。以下是**目標，不是保證**。

| Step／步驟 | Target／目標 |
| --- | --- |
| Confirm that we received your report／回覆已收到 | Within 7 days／7 天內 |
| First assessment／初步評估 | Within 30 days／30 天內 |

## What counts as a vulnerability／哪些算漏洞

In scope／屬於漏洞：

- the scanner connects to an address that is not in the configuration file／掃描器連線到設定檔以外的位址
- the scanner sends requests without consent to reset the knowledge base／沒有同意重設知識庫就發出請求
- release verification accepts a file it should reject／發行版驗證接受了應該拒絕的檔案

Not in scope／不屬於漏洞：

- The demo system and `examples/vulnerable-rag` are vulnerable on purpose.／示範系統與 `examples/vulnerable-rag` 是刻意做成有弱點的。
- Attacks the scanner does not detect are listed in the [README](README.md#what-it-cannot-test). Suggestions are welcome as public issues.／掃描器測不到的攻擊已列在 [README](README.zh-TW.md#測不到什麼)，歡迎用公開 issue 提出建議。
- Report a vulnerability you find in someone else's system to its owner, not here.／用本工具在別人的系統發現的漏洞，請通報該系統的擁有者。

What signatures can and cannot protect against is in the [threat model](docs/THREAT_MODEL.md).／簽章能防什麼、不能防什麼，見[威脅模型](docs/THREAT_MODEL.md)。
