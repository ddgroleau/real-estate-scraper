from datetime import datetime
from logging import Logger
import os
from bs4 import BeautifulSoup, Tag
import requests

from app.models.preforeclosure import Preforeclosure
from requests.adapters import HTTPAdapter
from urllib3.util.ssl_ import create_urllib3_context


class LegacySSLAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        ctx = create_urllib3_context()
        ctx.set_ciphers("DEFAULT@SECLEVEL=1")
        kwargs["ssl_context"] = ctx
        super().init_poolmanager(*args, **kwargs)


class HttpClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.mount("https://", LegacySSLAdapter())

    def get(self, url: str) -> str:
        response = self.session.get(url)
        response.raise_for_status()
        return response.text


class WebScraper:
    def __init__(self, logger: Logger):
        self.logger = logger
        self.http_client = HttpClient()
        self.__base_url = os.getenv("BASE_SCRAPER_URL", "")
        self.__towns_path = os.getenv("TOWN_SCRAPER_PATH", "")
        if len(self.__base_url) == 0 or len(self.__towns_path) == 0:
            raise Exception(
                "Base URL and Towns Path must be set in environment variables."
            )

    def scrape_preforeclosures(self) -> list[Preforeclosure]:
        towns = self.__scrape_base_page()
        preforeclosures = self.__scrape_town_list(towns)
        return preforeclosures

    def __scrape_base_page(self) -> dict[str, str]:
        self.logger.info("Scraping base page for town list...")

        base_page = self.http_client.get(self.__base_url + "/" + self.__towns_path)

        parsed = BeautifulSoup(base_page, "html.parser")
        town_links = parsed.find(id="ctl00_cphBody_Panel1")

        if not town_links:
            raise Exception("Failed to find town list on the base page.")

        towns = {}
        for town in town_links.find_all("a"):
            town_name = town.text.strip()
            town_url = self.__base_url + "/" + str(town["href"])
            towns[town_name] = town_url

        return towns

    def __scrape_town_list(self, towns: dict[str, str]) -> list[Preforeclosure]:
        preforeclosures = []

        if not towns or len(towns) == 0:
            self.logger.warning("No towns found to scrape.")
            return preforeclosures

        for town_name, town_url in towns.items():
            self.logger.info(f"Scraping town: {town_name} from URL: {town_url}")
            preforeclosures.extend(self.__scrape_town_homes(town_name, town_url))

        return preforeclosures

    def __scrape_town_homes(self, town_name, town_url) -> list[Preforeclosure]:
        preforeclosures = []

        if not town_url:
            self.logger.warning(f"No town URL provided for scraping town: {town_name}.")
            return preforeclosures

        town_page = self.http_client.get(town_url)
        table = BeautifulSoup(town_page, "html.parser").find(
            id="ctl00_cphBody_GridView1"
        )

        if not table:
            self.logger.warning(
                f"No data table found for town: {town_name} at URL: {town_url}. Skipping."
            )
            return preforeclosures

        rows = table.find_all("tr")[1:]  # Skip header row

        for row in rows:
            preforeclosure = self.__scrape_town_home(row, town_name, town_url)
            if preforeclosure is not None:
                preforeclosures.append(preforeclosure)

        return preforeclosures

    def __scrape_town_home(
        self, row: Tag, town_name: str, town_url: str
    ) -> Preforeclosure | None:
        cells = row.find_all("td")
        if len(cells) < 5:
            self.logger.warning(f"Skipping malformed row in town {town_name}: {row}")
            return None

        address_parts = []
        address_cell = cells[3]
        address_text = str(address_cell.text).strip()

        if "ADDRESS: " in address_text:
            address_parts = address_text.split("ADDRESS: ")
        elif "Residential " in address_text:
            address_parts = address_text.split("Residential ")

        if len(address_parts) < 2:
            self.logger.warning(
                f"Skipping row with unexpected address format in town {town_name}: {address_text}"
            )
            return None
        address = address_parts[1].strip()
        normalized_address = " ".join(address.split())

        notice_tag = cells[4].find("a")
        if not notice_tag or "href" not in notice_tag.attrs:
            self.logger.warning(
                f"Skipping row with missing notice link in town {town_name}: {row}"
            )
            return None
        notice_link = str(notice_tag["href"]).strip()

        sale_date_cell = cells[1]
        sale_date = ""
        if sale_date_cell is not None:
            current_year = datetime.now().year
            # We have to add a space between the year and time
            sale_date = (
                str(sale_date_cell.text)
                .replace(str(current_year), str(current_year) + " ")
                .strip()
            )

        preforeclosure = Preforeclosure(
            sale_date=sale_date,
            town=town_name,
            address=normalized_address,
            docket_number=cells[2].text.strip(),
            link=town_url,
            notice_link=self.__base_url + "/" + notice_link,
        )

        preforeclosure = self.__scrape_owner_info(preforeclosure)

        return preforeclosure

    def __scrape_owner_info(self, preforeclosure: Preforeclosure) -> Preforeclosure:
        if not preforeclosure.notice_link:
            self.logger.warning(
                f"No notice link found for preforeclosure at {preforeclosure.address} in town {preforeclosure.town}. Skipping owner info scraping."
            )
            return preforeclosure

        notice_page = self.http_client.get(preforeclosure.notice_link)

        case_caption = BeautifulSoup(notice_page, "html.parser").find(
            id="ctl00_cphBody_uEfileCaseInfo1_lblCaseCap"
        )
        if not case_caption:
            self.logger.warning(
                f"No case caption found on notice page for preforeclosure at {preforeclosure.address} in town {preforeclosure.town}. Skipping owner info scraping."
            )
            return preforeclosure

        case_caption_text = case_caption.text.strip()
        if not " v. " in case_caption_text:
            self.logger.warning(
                f"Unexpected case caption format for preforeclosure at {preforeclosure.address} in town {preforeclosure.town}: {case_caption_text}. Skipping owner info scraping."
            )
            return preforeclosure

        parts = case_caption_text.split(" v. ")
        if len(parts) >= 2:
            owner_part = parts[1]
            preforeclosure.owner = owner_part.replace("Et Al", "").strip()

        return preforeclosure
