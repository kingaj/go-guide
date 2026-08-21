.PHONY: all site pdf clean serve install

all: site pdf

install:
	pip install -r requirements.txt

site:            ## rebuild public/index.html from content/*.md
	python3 scripts/build_site.py

pdf:             ## rebuild public/Go-for-Java-Developers.pdf from content/*.md
	python3 scripts/build_pdf.py

serve:           ## preview the site at http://localhost:8000
	cd public && python3 -m http.server 8000

clean:
	rm -rf .build
