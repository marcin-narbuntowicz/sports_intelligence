from collectors.sofascore_collector import SofaScoreCollector

def get_matches():
    collector = SofaScoreCollector()
    return collector.get_matches()
