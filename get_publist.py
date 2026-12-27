try:
    import requests
    import argparse
    import re
    from urllib.parse import urlencode
    from pylatexenc.latexencode import utf8tolatex
    from html import unescape


    def normalize_ads_text(text):
        r'''
        Normalize weird unicode characters from ADS before LaTeX conversion.
        '''

        replacements = {
            '─': '--',
            '–': '--',
            '—': '---',
            '−': '-',
            '∼': r'$\sim$',
            '\u00a0': ' ',
        }

        for old, new in replacements.items():
            text = text.replace(old, new)

        return text


    def format_ads_title(title):
        """Convert ADS inline markup while preserving existing LaTeX formulas."""
        title = normalize_ads_text(unescape(title))
        commands = {
            'sup': 'textsuperscript',
            'sub': 'textsubscript',
            'i': 'textit',
            'em': 'emph',
            'b': 'textbf',
            'strong': 'textbf',
        }
        for tag, command in commands.items():
            title = re.sub(
                rf'<{tag}(?:\s+[^>]*)?>(.*?)</{tag}\s*>',
                rf'\\{command}{{\1}}',
                title,
                flags=re.IGNORECASE | re.DOTALL,
            )

        # Entity decoding can introduce characters with special TeX meanings.
        title = re.sub(r'(?<!\\)([&%#])', r'\\\1', title)
        return utf8tolatex(title, non_ascii_only=True)


    def format_name(name, name_of_interest):
        r'''
        Reformat names from 'Last, First' to 'First Last'
        and convert unicode characters into LaTeX-safe format.
        '''

        parts = name.split(',')

        if len(parts)==1:
            formatted_name = parts[0].strip()
        else:
            formatted_name = f'{parts[1].strip()} {parts[0].strip()}'

        if name_of_interest is not None and name_of_interest in name:
            return f'\\textbf{{{utf8tolatex(formatted_name)}}}'

        return utf8tolatex(formatted_name)


    def format_authors(authors, name_of_interest):
        r'''
        Format author list.
        '''

        formatted_authors = [
            format_name(author, name_of_interest)
            for author in authors
        ]

        formatted_name_of_interest = next(
            (
                author
                for author in formatted_authors
                if '\\textbf' in author
            ),
            None
        )

        if len(formatted_authors)==2:
            return ' & '.join(formatted_authors)

        elif len(formatted_authors)>3:

            first_three = ', '.join(formatted_authors[:3])
            others = ', '.join(formatted_authors[3:])

            if (
                formatted_name_of_interest is not None
                and formatted_name_of_interest in others
            ):
                return (
                    f'{first_three}, et al. '
                    f'(incl. {formatted_name_of_interest})'
                )

            return f'{first_three}, et al.'

        return ', '.join(formatted_authors)


    def format_latex_publication(pub, name):
        r'''
        Convert ADS publication entry into LaTeX item.
        '''

        authors = format_authors(pub['author'], name)

        title = format_ads_title(pub['title'][0])

        if 'doi' in pub and len(pub['doi'])>0:

            doi_link = f'https://doi.org/{pub["doi"][0]}'

            formatted_title = (
                f'``\\href{{{doi_link}}}{{{title}}},\'\''
            )

        else:
            formatted_title = f'``{title},\'\''

        pubname_raw = normalize_ads_text(pub['pub'])
        pubname = utf8tolatex(pubname_raw)

        volume = ''
        if 'volume' in pub:
            volume = f' {pub["volume"]}'

        page = ''
        if 'page' in pub and len(pub['page'])>0:
            page = f', {pub["page"][0]}'

        year = pub['year']

        return (
            f'\\item '
            f'{authors}, '
            f'{formatted_title} '
            f'\\textit{{{pubname}{volume}}}'
            f'{page} '
            f'({year})'
        )


    def is_refereed(pub):

        return (
            'property' in pub
            and 'REFEREED' in pub['property']
        )


    def is_conference_proceeding(pub):
        """Group ADS proceedings, individual papers and meeting abstracts."""
        return pub.get('doctype') in ('proceedings', 'inproceedings', 'abstract')


    def get_publications(
        ads_token,
        library_id,
        name=None,
        first_author=None,
        refereed=None,
        conference_proceedings=None
    ):
        r'''
        Query ADS and print LaTeX publication list.
        '''

        query = urlencode({
            'q': f'docs(library/{library_id})',
            'fl': (
                'first_author,author,title,pub,volume,'
                'pubdate,year,page,doi,property,doctype'
            ),
            'sort': 'pubdate desc',
            'rows': 1000
        })

        headers = {
            'Authorization': f'Bearer {ads_token}',
            'Accept': 'application/json',
            'User-Agent': (
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/136.0 Safari/537.36'
            ),
            'Referer': 'https://ui.adsabs.harvard.edu/'
        }

        url = (
            'https://api.adsabs.harvard.edu/v1/search/query'
            f'?{query}'
        )

        results = requests.get(
            url,
            headers=headers,
            timeout=30
        )

        results.raise_for_status()

        try:
            data = results.json()

        except Exception:
            raise

        if 'response' not in data:

            raise RuntimeError(
                'ADS API did not return "response" field'
            )

        publist = data['response']['docs']

        publist = sorted(
            publist,
            key=lambda x: x['pubdate'],
            reverse=True
        )

        if first_author is True:

            publist = [
                pub
                for pub in publist
                if name in pub['first_author']
            ]

        elif first_author is False:

            publist = [
                pub
                for pub in publist
                if name not in pub['first_author']
            ]

        if refereed is True:

            publist = [
                pub
                for pub in publist
                if is_refereed(pub)
            ]

        elif refereed is False:

            publist = [
                pub
                for pub in publist
                if not is_refereed(pub)
            ]

        if conference_proceedings is not None:
            publist = [
                pub for pub in publist
                if is_conference_proceeding(pub) == conference_proceedings
            ]

        out = ''

        for pub in publist:
            out += format_latex_publication(pub, name) + '\n'

        print(out)


    def main():

        parser = argparse.ArgumentParser(
            description='Fetch publication list from ADS.'
        )

        parser.add_argument(
            '--ads_token',
            required=True,
            help='ADS API token'
        )

        parser.add_argument(
            '--library_id',
            required=True,
            help='ADS library ID'
        )

        parser.add_argument(
            '--name',
            help='Name of interest'
        )

        parser.add_argument(
            '--first_author',
            help='True / False'
        )

        parser.add_argument(
            '--refereed',
            help='True / False'
        )

        parser.add_argument(
            '--conference_proceedings',
            type=str.lower,
            choices=('true', 'false'),
            metavar='{True,False}',
            help='True keeps only conference papers, proceedings and meeting '
                 'abstracts. False excludes them. Omit to keep all types.'
        )

        args = parser.parse_args()

        if args.first_author is not None:
            args.first_author = (
                args.first_author.lower()=='true'
            )

        if args.refereed is not None:
            args.refereed = (
                args.refereed.lower()=='true'
            )

        if args.conference_proceedings is not None:
            args.conference_proceedings = args.conference_proceedings == 'true'

        get_publications(
            ads_token=args.ads_token,
            library_id=args.library_id,
            name=args.name,
            first_author=args.first_author,
            refereed=args.refereed,
            conference_proceedings=args.conference_proceedings
        )


    if __name__ == '__main__':
        main()

except Exception as e:

    print(r'\item ' + repr(e))
