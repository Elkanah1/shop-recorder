# Shop recorder

The AI records receipts and sales pages from photos. You check each one against the paper. Then you get an Excel file with the month's report.

## Start

Unzip the folder and double-click `start_windows.bat`. Python must be installed. Type your Claude API key on the left of the page.

## Use

1. **Add photos:** one paper in each photo, flat and in good light.
2. **Check:** compare with the paper, correct any box, then click **Correct, save it**.
3. **M-Pesa:** add the statement to see what does not match (optional).
4. **Excel:** make and download the file.

## Good to know

- Photos are sent to Anthropic to be read. Ask the shop owner first, and cover PINs and ID numbers.
- Everything else stays on this computer, in the `data` folder. Never upload that folder to GitHub.
- The API key is not saved. The app asks for it each time.
- The default model is `claude-sonnet-5-6`. Set `SHOP_AGENT_MODEL` to use another.
- It has been tested with a stand-in for the AI, not yet with a real key or a real M-Pesa export.
- It records sales, purchases and expenses. Debts paid, owner money and bank transfers go into the Excel file by hand, on the **Other Money** sheet.
