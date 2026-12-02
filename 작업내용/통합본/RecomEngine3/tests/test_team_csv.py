import unittest
from quick_survey import cloud
from quick_survey.team_data import load
class CSVFlow(unittest.TestCase):
    def test_distribution_and_scores(self):
        cloud.start(); rows,cat,details,assets,reviews=load()
        self.assertEqual(len(rows),622);self.assertEqual(len(cat),622)
        self.assertEqual(sum(v['facts']['source_status']['igdb']=='missing' for v in rows.values()),8)
        rdr=rows[1174180]['facts']
        self.assertIn('tag:open_world',rdr['codes'])
        self.assertIsNone(rdr['price']['amount'])
        self.assertEqual(rdr['ratings']['steam_reviews']['total_reviews'],sum(rdr['ratings']['steam_reviews'][k] for k in ['total_negative','total_positive']))
        scores={'tag:open_world':6,'category:single_player':3}
        result=cloud.recommend(scores,{'platforms':['pc']})
        self.assertEqual(result['collection']['available'],622)
        for g in result['games']:
            f=rows[g['app_id']]['facts']
            self.assertEqual(g['score'],sum(v for k,v in scores.items() if k in f['codes']))
            self.assertTrue(g['evidence'])
        self.assertTrue(result['games'])
