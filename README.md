# Local Portfolio Tracker

A local-first holdings snapshot tracker for monthly brokerage exports.

The app now uses:

- FastAPI backend
- React/Vite frontend
- SQLite local database
- Raw CSV preservation under `data/imports/`
- yfinance live prices refreshed in the background

## Run In Development

Backend:

```bash
cd /Users/jmcilroy/scripts/investments
.venv/bin/uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd /Users/jmcilroy/scripts/investments/frontend
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

Open `http://127.0.0.1:5173`.

## Run With Docker

Set credentials first:

```bash
cp .env.example .env
```

Edit `.env` and change `PORTFOLIO_PASSWORD` and `PORTFOLIO_SECRET_KEY`.

Build and start the whole app:

```bash
cd /Users/jmcilroy/scripts/investments
docker compose up --build
```

Open `http://127.0.0.1:8000`.

If you do not create `.env`, Docker uses `admin` / `changeme`. Treat that as local-only; do not expose a container started with the default password.

The compose file mounts local `./data` into the container at `/app/data`, so the SQLite database and raw uploaded CSVs persist when the image or container is rebuilt.

Run in the background:

```bash
docker compose up --build -d
```

Stop it:

```bash
docker compose down
```

The **Net Worth** tab combines all tracked investment account balances (including cash) with saved manual valuations for property, vehicles, art, jewellery and other assets. Each property stores its market value and outstanding mortgage, and displays equity as value minus mortgage. Total assets include the full property value; total debts include its mortgage once. Other debts are entered separately. Manual entries use CAD, include a valuation date and optional notes, and can be added, edited or deleted. They persist in SQLite and do not change retirement projections. Avoid adding assets or debts already included in the totals.

Use **Generate Report** in Net Worth to download a one-page landscape PDF with summary totals, horizontal bars for investment accounts and net asset categories, property equity, and valuation dates. The report uses saved manual entries and current portfolio balances; save or cancel an open edit before generating it. More than 18 investment accounts are condensed into the 17 largest accounts plus an explicitly labelled remainder. The PDF is generated in memory and is not stored on the server.

Net Worth saves an initial baseline and then weekly snapshots on **Fridays at 5 p.m. America/Edmonton**, checked every minute by a dedicated server worker even when price refresh is disabled. The server must be running. A restart after Friday's deadline but within the same Monday-Sunday week saves that week's snapshot with the actual capture time; missing past weeks are not reconstructed. The first save after a weekly deadline serves as the baseline without creating a duplicate. Snapshots preserve investment balances from cached prices, saved asset values, mortgages, notes and valuation dates in SQLite. Editing or deleting current assets/accounts does not alter saved history. No market prices or manual valuations are refreshed by taking a snapshot.

Use **History & change reports** to save an additional snapshot now, select any earlier and later saved dates, compare account/category movements and download a branded one-page change PDF. Account matching uses persistent account IDs, preserving continuity across renames; added or removed accounts compare against zero on the missing side. Category changes use property equity and negative other debts, so their sum reconciles to the change in net worth. Changes include deposits, trades, withdrawals, debt payments and manual valuation edits, rather than measuring investment returns.

## Build Frontend

The **Dividend Foreast** tab models changes to dividend payments across all accounts. Each row groups a dividend paying stock by symbol, market and currency. Keep the current recorded dividend visible and enter a proposed dividend per share **per payment**, using the displayed stock currency and payment frequency. Account columns show the annual change in CAD plus current → proposed annual income; the footer and summary show the combined impact of all edits. USD payments are converted using each holding's cached exchange rate.

The model holds shares and exchange rates constant, assumes a full year at the proposed payment, and excludes taxes, DRIP, price changes and non-dividend holdings. Missing or inconsistent dividend, frequency, share or FX data makes affected totals unavailable. Enter zero to model a suspended dividend. **Reset assumptions** restores current payments. Edits survive switching tabs during the current session, but a page reload clears them; no saved dividend data is changed.

```bash
cd /Users/jmcilroy/scripts/investments/frontend
npm run build
```

After the frontend is built, FastAPI can serve the compiled app from `frontend/dist`.

## Import Holdings

Use **Import Holdings** to upload a brokerage CSV. The account is determined from the first line's account type (`RESP`, `TFSA`, `RRSP` or `Investment`, followed by `- Combined Holdings`) and the next line's owner. Account numbers before the type are ignored. Capitalization and extra spaces do not affect matching.

| CSV type | CSV owner | Existing account |
| --- | --- | --- |
| RESP | Any / omitted | RESP |
| TFSA | MICHELLE DUNNE | Michelle TFSA |
| RRSP | MICHELLE DUNNE | Michelle RRSP |
| Investment | MICHELLE DUNNE | Michelle Cash |
| Investment | JAMES MCILROY | Jamie Cash |
| RRSP | JAMES MCILROY | Jamie RRSP |
| TFSA | JAMES MCILROY | Jamie TFSA |

`Michelle Investment` and `Jamie Investment` are also accepted names for the Investment accounts. If both Cash and Investment accounts exist for the same person, the import stops with an ambiguity error. Unknown headers or owners, missing destination accounts, and ambiguous matches stop the upload without saving a CSV or changing holdings. Accounts must already exist; imports preserve their saved owner and settings. Optional cash overrides and duplicate-file detection still apply.

Command-line imports also detect the account automatically when `account_override` is omitted. An explicit override remains available for manual imports:

```bash
cd /Users/jmcilroy/scripts/investments
.venv/bin/python -c "from pathlib import Path; from server import import_path; print(import_path(Path('/Users/jmcilroy/Downloads/AccountHoldings-BookValue.csv'), account_override='Jamie RRSP'))"
```

Optional cash can be attached to the same monthly snapshot:

```bash
cd /Users/jmcilroy/scripts/investments
.venv/bin/python -c "from pathlib import Path; from server import import_path; print(import_path(Path('/Users/jmcilroy/Downloads/AccountHoldings-BookValue (2).csv'), account_override='Jamie RRSP', cash_balance=185959.41, cash_currency='CAD'))"
```

## Import Balance History

Use `History -> Upload History` for daily account marks. The importer supports either of these CSV shapes:

```csv
Date,Jamie RRSP,RESP,Jamie TFSA
2026-05-20,1299000.00,459500.00,134800.00
2026-05-21,1300489.72,460501.87,135052.03
```

```csv
Date,Account,Value
2026-05-20,Jamie RRSP,1299000.00
2026-05-20,RESP,459500.00
2026-05-21,Jamie RRSP,1300489.72
2026-05-21,RESP,460501.87
```

## Manual AWS Deployment With ECR And EC2

This is the simple deployment model:

- Build the Docker image on the Mac.
- Push it to a private ECR repository in the West Bragg AWS account.
- SSH into an EC2 instance.
- Pull the image from ECR.
- Run it with `/opt/portfolio-tracker/data` mounted to `/app/data`.

Use the West Bragg account only. Do not use the ATNV AWS profile.

Recommended placeholders:

```bash
AWS_ACCOUNT_ID=780710547275
AWS_REGION=us-east-1
ECR_REPOSITORY=portfolio-tracker
MAC_AWS_PROFILE=westbragg-deploy
EC2_DATA_DIR=/opt/portfolio-tracker/data
```

### AWS Console Setup

1. Use one AWS region.

   Use `us-east-1` everywhere below.

2. Create a private ECR repository.

   In AWS Console:

   - Open `Elastic Container Registry`.
   - Choose `us-east-1`.
   - Create repository.
   - Visibility: `Private`.
   - Repository name: `portfolio-tracker`.

3. Create a policy for pushing images from the Mac.

   In AWS Console:

   - Open `IAM -> Policies -> Create policy`.
   - Choose `JSON`.
   - Paste this policy.
   - Replace `<REGION>` and `<ACCOUNT_ID>`.
   - Name it `PortfolioTrackerEcrPushPolicy`.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EcrLogin",
      "Effect": "Allow",
      "Action": [
        "ecr:GetAuthorizationToken"
      ],
      "Resource": "*"
    },
    {
      "Sid": "EcrPushPortfolioTracker",
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability",
        "ecr:BatchGetImage",
        "ecr:CompleteLayerUpload",
        "ecr:DescribeImages",
        "ecr:DescribeRepositories",
        "ecr:GetDownloadUrlForLayer",
        "ecr:InitiateLayerUpload",
        "ecr:PutImage",
        "ecr:UploadLayerPart"
      ],
      "Resource": "arn:aws:ecr:<REGION>:<ACCOUNT_ID>:repository/portfolio-tracker"
    },
    {
      "Sid": "ReadOnlyEc2Lookup",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:DescribeSecurityGroups",
        "ec2:DescribeVpcs",
        "ec2:DescribeSubnets"
      ],
      "Resource": "*"
    }
  ]
}
```

4. Create an IAM group for deployers.

   In AWS Console:

   - Open `IAM -> User groups -> Create group`.
   - Group name: `PortfolioTrackerDeployers`.
   - Attach `PortfolioTrackerEcrPushPolicy`.

5. Create an IAM user for the Mac deployment.

   In AWS Console:

   - Open `IAM -> Users -> Create user`.
   - User name: `portfolio-tracker-deployer`.
   - Access type: CLI access key.
   - Add the user to `PortfolioTrackerDeployers`.
   - Save the access key ID and secret access key somewhere safe.

   This is the AWS user your Mac will use to push Docker images. It should not be used inside EC2.

6. Create an EC2 instance role for pulling images.

   In AWS Console:

   - Open `IAM -> Roles -> Create role`.
   - Trusted entity type: `AWS service`.
   - Use case: `EC2`.
   - Attach AWS managed policy: `AmazonEC2ContainerRegistryReadOnly`.
   - Optional but useful: attach `AmazonSSMManagedInstanceCore` if you want AWS Systems Manager access.
   - Role name: `portfolio-tracker-ec2-role`.

7. Attach the role to the EC2 instance.

   In AWS Console:

   - Open `EC2 -> Instances`.
   - Select the instance.
   - `Actions -> Security -> Modify IAM role`.
   - Choose `portfolio-tracker-ec2-role`.

8. Configure the EC2 security group.

   Keep this tight:

   - SSH `22`: your home/work IP only.
   - App port `8000`: your IP only for initial testing.
   - Later, use HTTPS on `443` with nginx or Caddy and remove public `8000`.

### Mac Setup

Configure the Mac AWS profile. Use the access key from `portfolio-tracker-deployer`.

```bash
aws configure --profile westbragg-deploy
```

Use:

- AWS Access Key ID: from the new IAM user.
- AWS Secret Access Key: from the new IAM user.
- Default region: `us-east-1`.
- Default output: `json`.

Verify the profile:

```bash
AWS_PROFILE=westbragg-deploy aws sts get-caller-identity
AWS_PROFILE=westbragg-deploy aws ecr describe-repositories --region us-east-1
```

Build and push the Docker image:

```bash
cd /Users/jmcilroy/scripts/investments

AWS_PROFILE=westbragg-deploy ./scripts/push-ecr.sh
```

Deploy the latest ECR image to EC2:

```bash
./scripts/deploy-ec2.sh
```

The deploy script requires `/opt/portfolio-tracker/.env` and `/opt/portfolio-tracker/data/portfolio.db` to exist on EC2. It always starts the container with `--env-file /opt/portfolio-tracker/.env`; starting the image without that env file will make the app use its built-in local defaults.

The script defaults to:

```bash
AWS_PROFILE=westbragg-deploy
AWS_REGION=us-east-1
ECR_REPOSITORY=portfolio-tracker
IMAGE_TAG=latest
PLATFORM=linux/amd64
```

Override any value inline when needed:

```bash
AWS_PROFILE=westbragg-deploy IMAGE_TAG=2026-05-22 ./scripts/push-ecr.sh
```

Copy the current local data to EC2 before the first run:

```bash
scp -r /Users/jmcilroy/scripts/investments/data ec2-user@<EC2_HOST>:/tmp/portfolio-data
```

### EC2 Setup

SSH into EC2:

```bash
ssh ec2-user@<EC2_HOST>
```

Install Docker on Amazon Linux:

```bash
sudo dnf update -y
sudo dnf install -y docker awscli
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
```

Log out and back in after `usermod`, then create the app directories:

```bash
sudo mkdir -p /opt/portfolio-tracker
sudo mv /tmp/portfolio-data /opt/portfolio-tracker/data
sudo chown -R ec2-user:ec2-user /opt/portfolio-tracker
```

Create the production env file:

```bash
cat > /opt/portfolio-tracker/.env <<'EOF'
PORTFOLIO_USERNAME=admin
PORTFOLIO_PASSWORD=change-this-password
PORTFOLIO_SECRET_KEY=change-this-to-a-long-random-secret
PORTFOLIO_COOKIE_SECURE=true
PORTFOLIO_PRICE_REFRESH_ENABLED=true
PORTFOLIO_PRICE_REFRESH_SECONDS=60
PORTFOLIO_PRICE_REFRESH_TIMEZONE=America/Edmonton
PORTFOLIO_PRICE_REFRESH_START=07:45
PORTFOLIO_PRICE_REFRESH_END=16:00
EOF
```

Generate a good secret on the Mac or EC2:

```bash
openssl rand -hex 32
```

Pull and run the image on EC2:

```bash
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=780710547275
ECR_REPOSITORY=portfolio-tracker
ECR_REGISTRY="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
IMAGE="$ECR_REGISTRY/$ECR_REPOSITORY:latest"

aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$ECR_REGISTRY"

docker pull "$IMAGE"

docker stop portfolio-tracker 2>/dev/null || true
docker rm portfolio-tracker 2>/dev/null || true

docker run -d \
  --name portfolio-tracker \
  --restart unless-stopped \
  --env-file /opt/portfolio-tracker/.env \
  -p 8000:8000 \
  -v /opt/portfolio-tracker/data:/app/data \
  "$IMAGE"
```

Check it:

```bash
docker ps
docker logs --tail 100 portfolio-tracker
curl http://127.0.0.1:8000/api/health
```

Back up the production data directory regularly:

```bash
tar -czf "$HOME/portfolio-tracker-data-$(date +%Y%m%d).tgz" -C /opt portfolio-tracker/data
```

## Notes

- Click **5Y Div Growth** on a stock's detail page to open a yield-on-cost forecast. Enter an investment amount in the stock's currency (default $10,000) and 1–50 forecast years (default 10). Annual dividend growth defaults to the stock's historical annualized rate over up to five years and can be edited; enter an assumption when history is unavailable. The table shows today's forward yield and each investment anniversary's shares, annual dividend per share, forward annual income and yield on the original investment. These income figures are annual run rates, not cash collected during each year.
- **Reinvest dividends (DRIP)** is off by default. Enabling it buys fractional shares at evenly spaced payments using the recorded payment frequency and an editable annual share-price growth assumption, defaulting to 0%. Dividend and price growth are applied throughout each year. Reinvestments do not change the original investment used for yield on cost. The forecast requires a positive current price and dividend plus a known payment frequency. It excludes taxes, fees, FX changes and additional contributions; assumptions are temporary and do not change saved holdings.

- The Drawdown table's yearly ROI includes price gains and dividends, calculated as `(ending balance + funded withdrawals - opening balance) / opening balance`. DRIP is counted once, shortfalls are excluded, and a zero opening balance shows n/a. Partial-year returns are not annualized.

- `Retirement` → `Drawdown` asks for retirement age, expected end-of-life age and annual withdrawal in CAD. It includes only Jamie and Michelle RSP/RRSP and named West Bragg/WB/WBFC accounts; ATNV and other personal accounts are excluded. West Bragg funds withdrawals first, followed by the RSPs. The annual chart shows West Bragg, combined RSP and total balances, with a yearly table of dividends, DRIP, withdrawals, remaining balances and shortfalls. Monthly calculations use each account's current CAD balance and cached dividend income, with a blended investment unit price rising at an editable 2% annually. Dividend per unit stays flat; fractional DRIP purchases earn subsequent dividends and sales reduce future dividends. Cash stays flat. All unused dividends remain in their source account. Withdrawals stay fixed before tax and are prorated for partial years; no inflation, contributions, CPP/OAS or mandatory withdrawals are modelled. Jamie's existing December 2, 1972 birth date sets ages; selecting his current age starts retirement today. Inputs remain while switching Retirement subtabs but reset when leaving Retirement.

- Open `Real Estate` → `Rental Condo` and enter an MLS number such as `A2338340` to retrieve the main photo, asking price, monthly condo fee, annual property taxes, bedrooms, bathrooms, floor area and reported condo-fee inclusions. Each lookup adds a property column to a spreadsheet-style comparison, with categories as rows: photo, property details, rent, financing, operating assumptions, cash flow, break-even rent and returns. Edit shaded assumption cells directly in the comparison sheet; cash flow, break-even rent and returns update immediately. Click an MLS heading to open its detailed model, then use Back to comparisons; each property retains its own edited inputs while switching. Re-entering an existing MLS opens its model without creating a duplicate. Remove individual comparisons or clear the list. The lookup is stateless: no listing records or scenario inputs are saved, and leaving Real Estate clears the comparisons. Existing saved-comparison storage from the previous version is removed on app startup.
- The comparison sheet and detailed model show floor area in square feet, monthly condo fee per square foot, full reported fee inclusions, and separate electricity/power, heat and parking coverage. Fee per square foot updates when the modelled condo fee changes. Square metres are converted when units are supplied; missing/zero area produces no ratio. Coverage uses only explicit fee-inclusion information: physical parking amenities or heating systems do not establish coverage. Unmentioned or conflicting coverage is “Not listed”; explicit exclusions are “Not included.” Enter only costs not already covered in the utilities/other-cost assumptions.
- Enter expected monthly rent and edit purchase price, down payment, mortgage rate, amortization, condo fee, taxes, insurance, utilities, vacancy, maintenance, management, other reserves and closing costs. The model shows positive/neutral/negative monthly cash flow, annual cash flow, break-even advertised rent, monthly mortgage payment, initial cash required, annual cash return on the down payment, annual cash return including closing costs, and an itemized monthly breakdown. Cash return is annual pre-tax cash flow divided by the relevant upfront cash, excluding appreciation and principal-repayment equity; a zero denominator displays n/a. New properties and Reset assumptions default rent to break-even, rounded to cents, when the listing supplies the required costs. Rent remains editable and does not automatically change when other assumptions are edited. Clearing rent leaves the cash-flow verdict pending while showing break-even rent. Missing condo fees or taxes must be entered rather than silently assumed to be zero.
- Mortgage payments use fixed-rate Canadian semi-annual compounding and include principal and interest. Vacancy reduces collected rent; maintenance and management percentages apply to collected rent. Closing costs affect initial cash, not monthly cash flow. Set down payment to 100% for cash purchase. Defaults are illustrative, and cash flow excludes income tax, default mortgage insurance, unentered special assessments, appreciation and financing eligibility.
- In a property's detailed model, choose `Find purchase price`, enter market monthly rent, a fixed down payment in CAD (excluding closing costs), and your desired monthly cash surplus. A $0 surplus solves for break-even; a positive surplus provides a cash-flow cushion. Replace the starting break-even rent with your market estimate. The model calculates the maximum purchase price, rounds down to cents, and compares it with asking. It uses the same mortgage and operating assumptions, holding entered taxes and condo fees fixed as price changes. If rent cannot cover operating costs and the desired surplus even without a mortgage, no price is shown. The comparison sheet reflects the selected mode's calculated price, financing and results; open the full model to change mode or the dollar down payment and surplus goal. Each property retains its mode and assumptions until leaving Real Estate.
- MLS lookup reads public CalgaryListings.com pages and covers listings available from that provider; it is not a direct MLS/CREA feed or a guarantee of Alberta-wide coverage. Missing fields and photos are labelled. Lookups carry a no-store response header; failed lookups leave the current temporary model intact.

- The `Retirement` → `Dividend Growth` subtab shows holdings in Jamie and Michelle’s RSP/RRSP accounts only (WBFC accounts are excluded from this exercise), aggregated across accounts by symbol and market, with current shares/units, CAD share price, dividend per payment, payment frequency, annual income and historical dividend growth. The first column shows only the symbol; descriptions and data notes are available on hover. Shares, prices, income and growth percentages are displayed as whole numbers; dividend amounts retain two decimals. Calculations retain fractional shares and full precision. Each future year uses one compact column: annual income above January 1 starting shares after DRIP. Hover over a year cell for projected price, dividend per share and the annual income increase. Payment frequency is available by hovering over the current dividend amount. A combined annual income total appears at the bottom; account subtotals are omitted. Scroll horizontally for future years.
- Retirement holding projections default to 10 years and 4% annual share-price growth; both are editable. Each holding uses its cached annualized historical dividend growth over up to five years, with a labelled flat-dividend fallback when growth history is unavailable. All dividends buy fractional shares at projected prices on an approximate evenly spaced payment schedule, using the recorded frequency or a labelled monthly fallback. New shares earn subsequent dividends. The first January includes only payments after the projection start date. Cash receives no price/dividend growth; holdings with missing projection inputs show n/a and are excluded from income totals. Annual income is a forward run rate, not actual cash collected during the year. FX rates stay fixed; deposits, withdrawals and taxes are not modelled.


- The first importer supports the BookValue holdings CSV layout with metadata rows, currency summaries, and a holdings table headed by `Asset type`.
- Cash balances are stored separately from securities, then included in account totals and allocation.
- Use the `Accounts` tab to set up account names, owners, account types, base currencies, and notes before importing holdings.
- Holdings imports require selecting an existing account. CLI imports must supply `--account-name`, or `account_override` when calling `import_path`; imports never create accounts.
- Admins can delete an account from the `Accounts` tab after confirmation. Deletion removes its holdings, cash, transactions, private-fund marks, and account history, and recalculates affected saved portfolio totals. Dates with no remaining accounts are removed. Original uploaded CSV files remain archived on disk.
- Positions are snapshot-based for now. Monthly uploads create import batches and the dashboard uses the latest batch for each account.
- Imported positions replace matching manual positions using ticker and market within the selected account, regardless of company-name differences. Original transactions remain in history; subsequent trades update the imported position.
- The holding trade dialog previews estimated annual and average monthly income changes, including DRIPs. New purchases, sales entered through the holding dialog, and DRIPs save an income estimate with the transaction using cached dividends and the exchange rate at entry. The Transactions table shows that saved income change in CAD. Older transactions and trades without dividend data show no estimate; monthly amounts are annual averages, not a payment schedule.
- New-holding trades look up cached dividend data by ticker and market, even when the selected account does not own that stock. Enter shares to preview annual and average monthly income in CAD. If no dividend history is cached, the form indicates that an estimate is unavailable.
- Leaving the company name blank on a trade reuses the known name for that ticker and market from other holdings. Existing manual positions labeled only with their ticker also display the known company name. An explicitly entered company name is preserved.
- Admins can open `Cash Balances` from the user menu to edit every account's CAD and USD cash in a grid. Enter, Tab, or leaving a cell saves it; Escape cancels an edit. Paste numeric rows from Excel into the CAD/USD columns to save a block together. Other balances and holdings are preserved, and changes made since the screen loaded require refreshing before saving.
- Open `Income` from the user menu to compare estimated annual dividend income week over week in CAD, including average monthly income and changes by account. The background worker saves a daily baseline and replaces it with an end-of-day estimate when that day's price data is available. Weeks run Monday–Sunday and use the last daily snapshot; the current week uses a live estimate. Admins can save today's snapshot manually. History begins with deployment; earlier weeks are not reconstructed. Cash interest and private-fund distributions are excluded. Each income snapshot preserves shares, dividend estimates, and exchange rates.
- Live prices are stored separately from imported holdings. The default Docker refresh interval is 60 seconds and can be changed with `PORTFOLIO_PRICE_REFRESH_SECONDS`.
- The background price fetcher only runs during the configured market window, defaulting to `07:45` through `16:00` in `America/Edmonton`.
- Canadian tickers are requested from Yahoo Finance with `.TO` suffixes, while US tickers are converted to CAD with `CAD=X`.
- After the market window closes, the background worker saves one account-balance snapshot per local market date when that day's price data is available.
- Uploaded history maps CSV account labels to existing account names and writes them to the same balance snapshot tables used by end-of-day saves.

- `Retirement` → `Die With Zero` takes retirement age, expected end-of-life age (both using Jamie’s birthday), and annual share-price growth. It solves for a fixed annual withdrawal before tax that exhausts the included West Bragg and Jamie/Michelle RSP balances at the selected age, without an earlier withdrawal shortfall. The tab shows annual income, an average monthly equivalent, a balance chart and annual income/balance details. It uses the same monthly model as Drawdown: dividends are additional to price growth, reinvested before retirement, with West Bragg drawn first; cash earns no growth. First and final calendar years are prorated. Income stays fixed in nominal CAD; the balance generally follows a curve. Taxes, inflation adjustments, CPP/OAS, mandatory withdrawals and new contributions are excluded. Zero is a modelled outcome under the chosen assumptions, not a guaranteed result.

- SGOV uses separate editable share-price and dividend growth assumptions, both defaulting to 0%; historical payout growth is not extrapolated and the global share-price growth input does not apply to SGOV. Its current dividend per share is held flat by default, while DRIP increases shares and future income. The table’s dividend growth column shows the applied rate.

### TFSA logins

Sign in as an administrator and open **Users → New User**. Give each person a separate username and password. Under **Access**, choose the TFSA for Stuart, Bridget or Callum. The selected access determines the book, regardless of the username.

TFSA users can preview and replace their own holdings, edit their cash, review their daily books and manage their own Fundamentals watchlist. Their stock detail pages show market data only. Household users retain all three books and the household views. Existing users keep their previous permissions when the database is upgraded.

CAD Book Value exports are stripped of identifying header rows before upload. The importer checks both reported securities totals, preserves per-position book costs and leaves cash editable.

### Buying a place

Household users can open **Real Estate → Buying a place**. Stuart, Bridget and Callum get a separate tab. Comparisons exist only while the tab is open.

Enter a Calgary MLS number such as A2338340 (CalgaryListings.com) or a seven-digit Vancouver Island MLS number such as 1042264 (JamieOdgers.com). Use the MLS number shown on REALTOR.ca rather than its internal URL ID. Manual entry is also available. Days on the listing site are shown separately from days on market. Verify any missing expenses and replace the example utility and home insurance estimates. Enter the down payment as cash or a percentage of the proposed price. The budget calculation keeps the indicated dollar amount of cash down and the property expenses fixed. It excludes closing costs and does not model lender qualification.

[ATB client rates](https://www.atb.com/resources/rates/mortgage-rates/) are cached for four hours. Closed rates take priority, followed by open variable rates when available. Enter a lender quote for blank products or to override any rate. Monthly payments use semi-annual compounding for fixed rates and monthly compounding for variable rates. Calculations use the entered rate without forecasting future changes. Check lender adjustments for amortizations over 25 years.

The model uses [Canadian down payment rules](https://www.canada.ca/en/financial-consumer-agency/services/mortgages/down-payment.html) and [CMHC premium rates](https://www.cmhc-schl.gc.ca/professionals/project-funding-and-mortgage-financing/mortgage-loan-insurance/mortgage-loan-insurance-homeownership-programs/premium-information-for-homeowner-and-small-rental-loans) for a traditional down payment on a primary residence.

### Kids summary

Household administrators and the household login `michelle` can open **Kids** to review all three TFSAs. Combined balances include cash when every imported account has a known cash balance. Otherwise the combined figure covers securities only. Combined daily change and ROI use the summed previous close and summed book cost respectively. Annual dividend income is estimated from the current positions. The monthly average divides that estimate by twelve.
