# Rewarded video ads

Ads a player chooses to watch for a reward (a free revive, a boost, a second chance) through `AdService`. Prices and the products around them: [monetization.md](monetization.md); receipts: [monetization.md](monetization.md#purchases).

## The reward is a developer product

- **Server:** `local reward = AdService:CreateAdRewardFromDevProductId(productId)`, then `AdService:ShowRewardedVideoAdAsync(player, reward, placementId?)`, which yields until the ad ends and returns an `Enum.ShowAdResult`: `ShowCompleted`, `AdNotReady`, `AdAlreadyShowing`, `InternalError`, `ShowInterrupted` or `InsufficientMemory` (read from the engine). Call it in `pcall`, in its own thread.
- **Grant only from the receipt, never from `ShowCompleted`:** a watched ad reaches `ProcessReceipt` as that product's receipt with `ProductPurchaseChannel` `Enum.ProductPurchaseChannel.AdReward` (the engine's channels: `InExperience`, `ExperienceDetailsPage`, `AdReward`, `CommerceProduct`) and `CurrencySpent` 0, through the same idempotent handler as a purchase. Measured with a synthetic `AdReward` receipt: the handler returned `PurchaseGranted` and revived the player with the run's 12,345 souls kept and no held revive spent.
- **Reuse the paid product as the reward** (the Robux revive as the ad revive), so an ad pays exactly what the purchase pays and every grant goes through one path.
- **The product is chosen in code, not in Creator Hub.** Monetization > Ads > Settings > Rewarded Video > Serving has only **Serving enabled** and **Limit ads for likely spenders**. An agent told an owner to pick the reward product there, and the owner found nothing to pick.
- **An ad receipt is not a purchase:** a game that announced every receipt in chat would have shown each watched ad as a Robux purchase. Skip purchase announcements and revenue events when the channel is `AdReward`, and track an analytics event of its own for ad rewards.

## The button (client)

- **Show it only when an ad can play:** `AdService:GetAdAvailabilityNowAsync(Enum.AdFormat.RewardedVideo)` (`RewardedVideo` is the only `Enum.AdFormat`), in `pcall`, asked as close as possible to showing the button and again after a failed ad. Show the button only when the result's `AdAvailabilityResult` is `Enum.AdAvailabilityResult.IsAvailable`; the others are `DeviceIneligible`, `ExperienceIneligible`, `InternalError`, `NoFill`, `PlayerIneligible` and `PublisherIneligible`. With no ad, the layout shows the paid options alone.
- **Register the shown button** for Creator Hub's ad analytics: `AdService:RegisterAdOpportunityAsync(guiButton, placementId?)` when it shows, `AdService:UnregisterAdOpportunity(guiButton)` when it hides. The unregister has no `Async`: `UnregisterAdOpportunityAsync` does not exist in the engine.
- **Keep it distinct from the paid option:** its own card and colour, a play glyph ("▶ WATCH AD"), a line saying what it gives, and a "PLAYING..." state while the ad runs. The paid option stays beside it.

## A timed choice around an ad (a death offer, a countdown)

- **Hold the countdown while the ad plays and while its receipt is due:** a death offer with a 12 s countdown set its deadline 90 s ahead when the ad started (ads run 6-30 s once loaded), then 60 s more for the receipt after `ShowCompleted`. Other choices answered BUSY meanwhile, so a respawn could not race the receipt.
- **An ad closed early or not served gives nothing:** say which ("The ad was closed early: no revive this time." or "No ad could play right now."), put the countdown back to a few seconds (6 s) and leave the other choices open.
- **A receipt arriving after the choice closed is kept,** not lost: the product grants something that waits (a held revive for the next death).

## Creator Hub and eligibility

- **Where:** Creator Hub > the game > Monetization > Ads, with tabs Analytics, Settings, Placements and Eligibility. Ad Type controls are gone from Settings; clickable web ads and app promotion ads are on for every experience.
- **Limit ads for likely spenders** (seen on in an eligible game; its effect read from its name, not measured): players Roblox judges likely to spend are served fewer ads, so they see the paid option alone more often. A tester who spends may never see the ad button: suspect the setting before the code.
- **Eligibility checklist** (the Eligibility tab): the experience or community owner ID-verified and at least 13; 2-Step Verification on; the experience public; the content rating questionnaire completed without free-form UGC, strong language, romance or social hangout with private spaces; 2,000 unique visitors a month. An eligible game shows **Eligible** there.
- **Placements are optional:** a placement id passed to `ShowRewardedVideoAdAsync` and `RegisterAdOpportunityAsync` reports that button's ads on its own row; without one they report under the default placement. Keep the id in config, 0 for none.

## Testing

- **Studio serves no ads,** so test the flow through stand-ins guarded by `RunService:IsStudio()`: a server setter that makes the ad call wait 1 s and return a chosen `Enum.ShowAdResult`, and a player attribute that makes the client treat an ad as available. Then send a synthetic receipt (`ProductPurchaseChannel` `AdReward`, `CurrencySpent` 0, a fresh `PurchaseId`) through the receipt handler. Measured that way: an interrupted ad left the offer open with 6 s back and the prompt cleared; a completed ad held it with respawn refused; the receipt revived the player, spent no held revive and posted no purchase announcement. Remove the synthetic receipts from the test save afterwards.
- **A real ad needs** the published game, eligible and with serving on, on a live server; the tester may be excluded by the likely-spenders limit.
