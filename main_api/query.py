import json
from elasticsearch import Elasticsearch
import numpy as np
from .get_npi import get_npi_data
from collections import defaultdict
from ..query_physician.controller import QUERY_PHYSICIAN
from datetime import datetime

class QueryWithCUI:

    def __init__(self, config_file: str):
        """
        Initialize the QueryWithCUI class.
        
        :param config_file: Path to the JSON configuration file containing Elasticsearch settings.
        """
        with open(config_file) as f:
            config = json.load(f)
        # Connect to Elasticsearch using credentials from config
        self.es = Elasticsearch(config['es_server'], http_auth=(
            config['es_user'], config['es_password']))
        self.cui_index = config['cui_index']
        self.data_index = config['data_index']

    def search(self, text, page, size, 
               laboratory_procedure=False, therapeutic_procedure=False, diagnostic_procedure=False, 
               number_of_years=23, hlowest=0, hhighest=2000,
               title_boost = 20, author_boost = 10, phrase_boost = 1, word_boost = 1, cui_boost = 1, abstract_weight = 0.5, keyword_weight = 0.75):
        """
        Search for articles based on a text query.
        
        :param text: User query string.
        :param page: Page number for pagination.
        :param size: Number of results per page.
        :param laboratory_procedure: Filter for laboratory procedures.
        :param therapeutic_procedure: Filter for therapeutic procedures.
        :param diagnostic_procedure: Filter for diagnostic procedures.
        :param number_of_years: Filter articles from the last N years.
        :param hlowest: Minimum h-index score.
        :param hhighest: Maximum h-index score.
        :param title_boost: Boost factor for matches in title.
        :param author_boost: Boost factor for matches in authors.
        :param phrase_boost: Boost factor for phrase matches.
        :param word_boost: Boost factor for word matches.
        :param cui_boost: Boost factor for CUI matches.
        :param abstract_weight: Weight for matches in abstract.
        :param keyword_weight: Weight for matches in keywords.
        :return: List of search results.
        """
        # Extract CUIs (Concept Unique Identifiers) from the query text
        cui, score, _, _ = self.get_cui_from_multiple_query(
            self.cui_index, text)
        
        # Perform search using extracted CUIs and other parameters
        result = self.get_search_result(self.data_index, text, cui, score, size, page, 
                                        laboratory_procedure, therapeutic_procedure, diagnostic_procedure, 
                                        number_of_years, hlowest, hhighest,
                                        title_boost, author_boost, phrase_boost, word_boost, cui_boost, abstract_weight, keyword_weight)
        output = []
        for doc in result['hits']['hits']:
            cat = doc['_source']['categories']
            date = doc['_source']['publication_year']
            authors = doc['_source']['authors']
            output.append({
                "pmid": doc['_source']['pmid'],
                "title": doc['_source']['title'],
                "publication_year": date,
                "cuis": {k: [{'cui': i['CUI'], 'string': i['string']} for i in cat[k]] for k in cat},
                "url": doc['_source']['url'],
                "authors": authors
            })
        return output

    def search_authors(self, text,
                       laboratory_procedure=False, therapeutic_procedure=False, diagnostic_procedure=False, 
                        number_of_years=23, hlowest=0, hhighest=2000,
                        title_boost = 2000, author_boost = 1000, phrase_boost = 200, word_boost = 100, cui_boost = 1, abstract_weight = 0.5, keyword_weight = 0.75):
        """
        Search for authors (experts) based on a text query.
        
        Similar parameters to search(), but returns author metadata grouped by NPI or author name.
        """
        # Extract CUIs from the query text
        cui, score, _, _ = self.get_cui_from_multiple_query(
            self.cui_index, text)
        
        # Perform search to get relevant articles first
        result = self.get_search_result(self.data_index, text, cui, score, 100, 1,
                                        laboratory_procedure, therapeutic_procedure, diagnostic_procedure, 
                                        number_of_years, hlowest, hhighest,
                                        title_boost, author_boost, phrase_boost, word_boost, cui_boost, abstract_weight, keyword_weight)
        
        # Initialize data structures for aggregating author info
        author_pmids = defaultdict(list)
        author_metadata = {}
        address_set = defaultdict(set)
        organization_set = defaultdict(set)
        npi_match_count = defaultdict(int)
        
        # Iterate through search results to aggregate author data
        for doc in result['hits']['hits']:
            for npi_data in doc['_source']['authors']:
                if 'npi' in npi_data:
                    npi_data['name'] = [npi_data['parsed_name']]
                    if npi_data['author'] == "" and npi_data['npi'] == "":
                        continue
                    
                    # Handle authors without NPI matching first (fallback)
                    if npi_data['author'] != '':
                        if npi_data['author'] in author_metadata:
                            if 'address' in npi_data:
                                for add in npi_data['address']:
                                    if add['city'] + '--' + add['state'] not in address_set[npi_data['author']]:
                                        address_set[npi_data['author']].add(add['city'] + '--' + add['state'])
                                        author_metadata[npi_data['author']]['address'].append(add)
                            if 'organization' in npi_data:
                                for add in npi_data['organization']:
                                    if add['organization_name'] + '--' + add['city'] + '--' + add['state'] not in organization_set[npi_data['author']]:
                                        organization_set[npi_data['author']].add(add['organization_name'] + '--' + add['city'] + '--' + add['state'])
                                        author_metadata[npi_data['author']]['organization'].append(add)
                        else:
                            if 'address' in npi_data:
                                for add in npi_data['address']:
                                    address_set[npi_data['author']].add(add['city'] + '--' + add['state'])
                            else:
                                npi_data['address'] = []
                            if 'organization' in npi_data:
                                for add in npi_data['organization']:
                                    organization_set[npi_data['author']].add(add['organization_name'] + '--' + add['city'] + '--' + add['state'])
                            else:
                                npi_data['organization'] = []
                            author_metadata[npi_data['author']] = npi_data
                        author_pmids[npi_data['author']].append(
                            doc['_source']['pmid'])
                            
                    # Handle authors with NPI
                    if npi_data['npi'] != '':
                        key = npi_data['npi']
                        if npi_data['author']:
                            npi_match_count[npi_data['author']] += 1
                        if key in author_metadata:
                            if 'address' in npi_data:
                                for add in npi_data['address']:
                                    if add['city'] + '--' + add['state'] not in address_set[key]:
                                        address_set[key].add(add['city'] + '--' + add['state'])
                                        author_metadata[key]['address'].append(add)
                            if 'organization' in npi_data:
                                for add in npi_data['organization']:
                                    if add['organization_name'] + '--' + add['city'] + '--' + add['state'] not in organization_set[key]:
                                        organization_set[key].add(add['organization_name'] + '--' + add['city'] + '--' + add['state'])
                                        author_metadata[key]['organization'].append(add)
                        else:
                            if 'address' in npi_data:
                                for add in npi_data['address']:
                                    address_set[key].add(add['city'] + '--' + add['state'])
                            else:
                                npi_data['address'] = []
                            if 'organization' in npi_data:
                                for add in npi_data['organization']:
                                    organization_set[key].add(add['organization_name'] + '--' + add['city'] + '--' + add['state'])
                            else:
                                npi_data['organization'] = []
                            author_metadata[key] = npi_data
                        author_pmids[key].append(doc['_source']['pmid'])

        output = []
        check_key = set()
        for k, v in sorted(author_metadata.items(), key=lambda item: len(author_pmids[item[0]]), reverse=True):
            if k in npi_match_count:
                continue
            if k not in check_key:
                v['pmids'] = author_pmids[k]
                v['pmids_count'] = len(author_pmids[k])
                output.append(v)
                check_key.add(k)

        taxonomy_result = set()
        for i in output:
            if 'taxonomy' in i:
                for s in i['taxonomy']:
                    taxonomy_result.add(s['taxonomy'])
        t_data = QUERY_PHYSICIAN.get_taxonomy_data(list(taxonomy_result))

        hosptial_result = set()
        for i in output:
            if 'hospital_affiliation' in i:
                for s in i['hospital_affiliation']:
                    if isinstance(s['id'], float):
                        s['id'] = int(s['id'])
                    if isinstance(s['id'], int):
                        s['id'] = str(s['id'])
                    hosptial_result.add(s['id'])
        h_data = QUERY_PHYSICIAN.get_hospital_data(list(hosptial_result))

        real_output = []
        for i in output:
            score = []
            if 'taxonomy' in i:
                for s in i['taxonomy']:
                    tax_key = set()
                    for k in t_data[s['taxonomy']]:
                        if k not in tax_key:
                            s[k] = t_data[s['taxonomy']][k]
                            tax_key.add(k)
            if 'hospital_affiliation' in i:
                hospital_affiliation = []
                for s in i['hospital_affiliation']:
                    if isinstance(s['id'], float):
                        s['id'] = int(s['id'])
                    if isinstance(s['id'], int):
                        s['id'] = str(s['id'])
                    if s['id'] not in h_data:
                        continue
                    hos = h_data[s['id']]
                    hospital_affiliation.append(hos)
                    score.append(hos['combined_score'])
                i['hospital_affiliation'] = hospital_affiliation
            if len(score) > 0:
                score = sum(score) / len(score)
            else:
                score = 0
            mips = ""
            if 'final_MIPS_score' in i:
                mips = i['final_MIPS_score']
                del i['final_MIPS_score']
                if mips == "":
                    mips = 0
                i['quality_scores'] = {
                    "final_MIPS_score": mips,
                    "overall_hospital_scores": score
                }
            real_output.append(i)
        return real_output

    def search_cui(self, text):
        cuis, scores, terms, tuis = self.get_cui_from_multiple_query(
            self.cui_index, text)
        
        cuis = np.array([c for cc in cuis for c in cc])
        scores = np.array([c for cc in scores for c in cc])
        terms = np.array([c for cc in terms for c in cc])
        tuis = np.array([c for cc in tuis for c in cc])

        index = np.argsort(scores)[::-1]
        cuis = cuis[index][:20]
        scores = scores[index][:20]
        terms = terms[index][:20]
        tuis = tuis[index][:20]

        return [{"cui": c, "score": s, "term": e, "tui": t} for c, s, e, t in zip(cuis, scores, terms, tuis)]

    def search_by_authors(self, page, size, first_name, last_name, first_initial, middle_initial, last_initial, npi):
        npis_out = QUERY_PHYSICIAN.get_physician({"npis": npi})
        if len(npis_out) == 0 and npi != "":
            return []
        # print(npis_out)
        first_name = npis_out[0]['name'][0]['first_name']
        last_name = npis_out[0]['name'][0]['last_name']
        middle_initial = npis_out[0]['name'][0]['middle_name']
        query = self.generate_by_author(page, size, first_name, last_name, first_initial, middle_initial, last_initial)
        result = self.es.search(index=self.data_index, explain=True, body=query)
        output = []
        for doc in result['hits']['hits']:
            cat = doc['_source']['categories']
            date = doc['_source']['publication_year']
            authors = doc['_source']['authors']
            # npis = get_npi_data(doc['_source']['pmid'], doc['_source'])
            # for a, npi_data in zip(authors, npis):
            #     if 'npi' in npi_data:
            #         a['npi'] = npi_data['npi']
            #         a['parsed_name'] = npi_data['parsed_name']
            #     else:
            #         a['npi'] = ""
            #     a['author_name'] = ""
            #     if 'first_name' in a and a['first_name'] != '' and a['first_name'] is not None:
            #         a['author_name'] += a['first_name'] + ' '
            #     if 'middle_initial' in a and a['middle_initial'] != '' and a['middle_initial'] is not None:
            #         a['author_name'] += a['middle_initial'] + ' '
            #     a['author_name'] += a['last_name']

            output.append({
                "pmid": doc['_source']['pmid'],
                "title": doc['_source']['title'],
                "publication_year": date,
                # "cuis": {k: [{'cui': i['CUI'], 'string': i['string']} for i in cat[k]] for k in cat},
                "url": doc['_source']['url'],
                # "authors": authors
            })
        return output

    def generate_by_author(self, page, size, first_name, last_name, first_initial, middle_initial, last_initial):
        """
        Generate Elasticsearch query to find articles by a specific author.
        Constructs a nested query on the 'authors' field.
        
        :param page: Page number.
        :param size: Page size.
        :param first_name: Author's first name.
        :param last_name: Author's last name.
        :param first_initial: Author's first initial.
        :param middle_initial: Author's middle initial.
        :param last_initial: Author's last initial.
        :return: Elasticsearch query body.
        """
        must_list = []
        if first_name != "":
            must_list.append({ # First name exact match
                    "match": {
                        "authors.first_name.keyword": {
                            "query": first_name
                        }
                    }
                })
        if last_name != "":
            must_list.append({ # Last name exact match
                    "match": {
                        "authors.last_name.keyword": {
                            "query": last_name
                        }
                    }
                })
        
        if first_initial != "":
            must_list.append({ # First initial prefix match
                    "match_bool_prefix": {
                        "authors.first_name.keyword": {
                            "query": first_initial
                        }
                    }
                })
        if middle_initial != "":
            must_list.append({ # Middle initial prefix match
                    "match_bool_prefix": {
                        "authors.middle_initial.keyword": {
                            "query": middle_initial
                        }
                    }
                })
        if last_initial != "":
            must_list.append({ # Last initial prefix match
                    "match_bool_prefix": {
                        "authors.last_name.keyword": {
                            "query": last_initial
                        }
                    }
                })
        
        return {
            "from": (page - 1) * size,
            "size": size,
            "query": {
                "nested": {
                    "path": "authors",
                    "query": {
                        "bool": {
                            "must": must_list,
                        }
                    },
                    "inner_hits": {} 
                }
            }
        }

    def _get_search_query(self, query, cui, title_boost, author_boost, phrase_boost, word_boost, cui_boost, abstract_weight, keyword_weight):
        """
        Construct the Elasticsearch query DSL for a single search term.
        Uses function_score to weight different fields (title, abstract, keywords, authors).
        
        :param query: Search term.
        :param cui: List of CUIs associated with the query.
        :param title_boost: Boost for title matches.
        ... (and other boost/weight parameters)
        :return: Function score query object.
        """
        filter_list = [
                    {
                      "filter": {  # Keywords and predicted terms match
                            "multi_match": {
                                "query": query,
                                "fields": ["keywords", "predicted"],
                                "operator": "and"
                            }
                        },
                        "script_score": {
                            "script": {
                              "source": f"(sigmoid(2.73, 1, _score) - 0.5) * {word_boost * keyword_weight} + 1"
                            }
                          }
                    },
                    {
                      "filter": {  # Title phrase match
                            "multi_match": {
                                "type": "phrase",
                                "query": query,
                                "fields": ["title"],
                                "tie_breaker": 0
                            }
                        },
                        "weight": phrase_boost + 1
                    },
                    {
                      "filter": {  # Abstract phrase match
                            "multi_match": {
                                "type": "phrase",
                                "query": query,
                                "fields": ["abstract"],
                                "tie_breaker": 0
                            }
                        },
                      "weight": phrase_boost * abstract_weight + 1
                    },
                    {
                       "filter": { # Author name match
                           "match": {
                                "authors.Name.keyword": {
                                    "query": query
                                }
                            }
                       },
                       "weight": author_boost + 1
                    },
                    {
                       "filter": { # Title exact match
                           "match": {
                                "title.keyword": {
                                    "query": query
                                }
                            }
                       },
                       "weight": title_boost + 1
                    }
                  ]
        if 'phase 1' != query.lower() and 'phase 2' != query.lower() and 'phase 3' != query.lower():
            filter_list += [{
                      "filter": {  # Title, abstract phrase
                            "multi_match": {
                                "query": query,
                                "fields": ["title"],
                                "operator": "and"
                            }
                        },
                        "script_score": {
                            "script": {
                              "source": f"(sigmoid(2.73, 1, _score) - 0.5) * {word_boost} + 1"
                            }
                          }
                    },
                    {
                      "filter": {  # Title, abstract phrase
                            "multi_match": {
                                "query": query,
                                "fields": ["abstract"],
                                "operator": "and"
                            }
                        },
                        "script_score": {
                            "script": {
                              "source": f"(sigmoid(2.73, 1, _score) - 0.5) * {word_boost * abstract_weight} + 1"
                            }
                          }
                    },
                    {
                      "filter": {  # Title, abstract phrase
                            "multi_match": {
                                "query": query,
                                "fields": ["keywords", "predicted"],
                                "operator": "and"
                            }
                        },
                        "script_score": {
                            "script": {
                              "source": f"(sigmoid(2.73, 1, _score) - 0.5) * {word_boost * keyword_weight} + 1"
                            }
                          }
                    }]
        if len(cui) > 0:   
            filter_list.append({
                        "filter": {
                            "bool": {
                                "should": [{
                                    "multi_match": {
                                        "type": "cross_fields",
                                        "query": c,
                                        "fields": ["categories.*.CUI.keyword"]
                                    }
                                } for c in cui],
                                "minimum_should_match": 1
                            }
                        },
                        "weight": cui_boost + 1
                    })

        return {
                "function_score": {
                  "query":  {"match_all": {}},
                  "functions": filter_list,
                  "score_mode": "max",
                  "boost_mode": "max",
                  "min_score": 1.0000001
                }
              }
    

    def get_search_result(self, index_name, query, cui, score, 
                          size=10, page=1, laboratory_procedure=False, therapeutic_procedure=False, diagnostic_procedure=False, 
                          number_of_years=23, hlowest=0, hhighest=2000,
                          title_boost = 10000, author_boost = 2000, phrase_boost = 200, word_boost = 100, cui_boost = 1, abstract_weight = 0.5, keyword_weight=0.75):
        should_list = []
        for q, cc in zip(query.split(";"), cui):
            if q.strip() != "":
                should_list.append(
                    self._get_search_query(q.strip(), cc, title_boost, author_boost, phrase_boost, word_boost, cui_boost, abstract_weight, keyword_weight)
                )
        current_year = datetime.now().year
        must_list = [
        {
            "constant_score": {
                "filter": {
                    "range": {
                        "publication_year": {
                            "gte": current_year - ( number_of_years - 1 ),
                            "lte": current_year,
                            "boost": 0
                        }
                    }
                },
                "boost": 0
            }
        }, 
        {
            "constant_score": {
                "filter": {
                    "range": {
                        "hindex": {
                            "gte": hlowest,
                            "lte": hhighest,
                            "boost": 0
                        }
                    }
                },
                "boost": 0
            }
        }
        ]
        if laboratory_procedure:
            must_list.append(
                {
                    "exists": {
                        "field": "categories.laboratory_procedure",
                        "boost": 0
                    }
                }
            )
        if therapeutic_procedure:
            must_list.append(
                {
                    "constant_score": {
                        "filter": {
                            "bool": {
                                "should": [
                                    {
                                        "exists": {
                                            "field": "categories.therapeutic_procedure",
                                            "boost": 0
                                        }
                                    },
                                    {
                                        "exists": {
                                            "field": "categories.pharmacologic_substance",
                                            "boost": 0
                                        }
                                    },
                                    {
                                        "exists": {
                                            "field": "categories.antibiotic",
                                            "boost": 0
                                        }
                                    },
                                    {
                                        "exists": {
                                            "field": "categories.clinical_drug",
                                            "boost": 0
                                        }
                                    }
                                ]
                            }
                        },
                        "boost": 0
                    }
                    
                }
            )
        if diagnostic_procedure:
            must_list.append(
                {
                    "exists": {
                        "field": "categories.diagnostic_procedure",
                        "boost": 0
                    }
                }
            )
         
        
        result = self.es.search(index=index_name, explain=True, body={
            "from": (page - 1) * size,
            "size": size,
            "query": {
                "bool": {
                    "must": must_list + should_list,
                }
            }
        })
        return result

    def _get_cui_es_query(self, query):
        return [
            {
                "match": {
                    "string.keyword": {
                        "query": query,
                        "boost": 100
                    }
                }
            },
            {
                "match_phrase": {
                    "string": {
                        "query": query,
                        "boost": 50
                    }
                }
            },
            {
                "match": {
                    "string": query
                }
            }
        ]

    def get_cui_from_multiple_query(self, index_name, multi_query, size=5):
        all_CUIs = []
        all_scores = []
        all_examples = []
        all_tui = []
        for q in multi_query.split(";"):
            if q.strip() == "" or len(q.strip().lower()) <= 3:
                all_CUIs.append([])
                all_scores.append([])
                all_examples.append([])
                all_tui.append([])
            else:
                cui_result = self.get_cui_from_query(
                    index_name, q.strip().lower(), size)
                cuis = np.array(cui_result["cui"])
                scores = np.array(cui_result["score"])
                terms = np.array(cui_result["term"])
                tuis = np.array(cui_result["tui"])

                index = np.argsort(scores)[::-1]
                cuis = cuis[index]
                scores = scores[index]
                terms = terms[index]
                tuis = tuis[index]

                all_CUIs.append(cuis)
                all_scores.append(scores)
                all_examples.append(terms)
                all_tui.append(tuis)

        return all_CUIs, all_scores, all_examples, all_tui

    def get_cui_from_query(self, index_name, query, size=5):
        body = {
            "query": {
                "script_score": {
                    "query": {
                        "bool": {
                            "should": self._get_cui_es_query(query),
                            "minimum_should_match": 1
                        }
                    },
                    "script": {
                        "source": "_score + Math.log(doc['freq'].value + 1)"
                    }
                }
            },
            "aggs": {
                "best_cui": {
                    "terms": {
                        "field": "cui.keyword",
                        "size": size,
                        "order": {
                            "max_score": "desc"
                        }
                    },
                    "aggs": {
                        "max_score": {
                            "max": {
                                "script": "_score"
                            }
                        },
                        "preferred_term": {
                            "terms": {
                                "field": "preferred_term.keyword",
                                "size": 1
                            }
                        },
                        "tui": {
                            "terms": {
                                "field": "tui.keyword",
                                "size": 1
                            }
                        }
                    }
                }
            }
        }
        result = self.es.search(index=index_name, body=body)

        scores = []
        cui = []
        example = []
        tui = []
        max_score = 0
        out_set = set()
        for cc in result['aggregations']['best_cui']['buckets']:
            score = cc['max_score']['value']
            if score < 20:
                continue
            if score > max_score - (max_score * 0.05):
                if max_score == 0:
                    max_score = score
            else:
                continue
            if cc['key'] in out_set:
                continue
            out_set.add(cc['key'])
            scores.append(cc['max_score']['value'])
            cui.append(cc['key'])
            example.append(cc['preferred_term']['buckets'][0]['key'])
            tui.append(cc['tui']['buckets'][0]['key'])

        return {
            "cui": cui,
            "score": scores,
            "term": example,
            "tui": tui
        }
