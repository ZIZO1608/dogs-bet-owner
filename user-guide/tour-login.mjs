// Logs in to the demo panel before check-tour.sh walks the tours.
export default async (page) => {
  await page.fill('[name="username"]', process.env.TOUR_USER);
  await page.fill('[name="password"]', process.env.TOUR_PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForURL((u) => u.pathname === "/");
  if (!process.env.TOUR_NEW_BOT) return;
  // Stop on the page that waits for Telegram: its tour is offered only there.
  await page.goto(new URL("/bots", page.url()).href);
  await page.fill('[data-tour="main-token"]', "700700:demo-demo-demo-demo-demo-demo-demo-1");
  await page.click('form[action="/bots/main"] button');
  await page.waitForURL(/main=ok/);
  await page.goto(new URL("/bots/new", page.url()).href);
  await page.fill('[name="name"]', "Tour bot");
  await page.click('[data-tour="new-save"]');
  await page.waitForURL(/\/bots\/auto\//);
};
