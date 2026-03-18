import logging
from dotenv import load_dotenv
from app.services.data_writer import DataWriter
from app.services.web_scraper import WebScraper

load_dotenv()

logging.basicConfig(
    filename="app.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)
scraper = WebScraper(logging.getLogger(name=f"{WebScraper.__name__}"))
data_writer = DataWriter(logging.getLogger(name=f"{DataWriter.__name__}"))


def main():
    logger.info("Starting the application...")

    try:
        preforeclosures = scraper.scrape_preforeclosures()
        logger.info(f"Scraped {len(preforeclosures)} preforeclosure records.")
        data_writer.write_to_csv(preforeclosures, "preforeclosures.csv")
        logger.info("Data written to preforeclosures.csv successfully.")

    except Exception as e:
        logger.error(f"A fatal error occurred: {e}")

    finally:
        logger.info("Application finished.")


if __name__ == "__main__":
    main()
