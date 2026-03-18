import csv

from urllib import parse

from app.models.preforeclosure import Preforeclosure


class DataWriter:
    def __init__(self, logger):
        self.logger = logger

    def write_to_csv(self, preforeclosures: list[Preforeclosure], filename: str):
        if not preforeclosures:
            self.logger.warning("No preforeclosure data to write to CSV.")
            return

        with open(filename, "w", newline="") as csvfile:
            fieldnames = [
                "Docket Number",
                "Town",
                "Address",
                "Owner",
                "Sale Date",
                "Link",
                "Notice Link",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            csvfile.truncate(0)  # Clear the file before writing
            writer.writeheader()

            for preforeclosure in preforeclosures:
                writer.writerow(
                    {
                        "Docket Number": preforeclosure.docket_number,
                        "Town": preforeclosure.town,
                        "Address": preforeclosure.address,
                        "Owner": preforeclosure.owner,
                        "Sale Date": preforeclosure.sale_date,
                        "Link": parse.quote(preforeclosure.link, safe=":/?&="),
                        "Notice Link": parse.quote(
                            preforeclosure.notice_link, safe=":/?&="
                        ),
                    }
                )
