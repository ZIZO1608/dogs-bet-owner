// Logs in to the demo panel before check-tour.sh walks the tours.
export default async (page) => {
  await page.fill('[name="username"]', process.env.TOUR_USER);
  await page.fill('[name="password"]', process.env.TOUR_PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForURL((u) => u.pathname === "/");
};
