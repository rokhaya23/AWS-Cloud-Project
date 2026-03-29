# ================================
# 1. Import des bibliothèques
# ================================

import json  # Manipulation des données JSON
import boto3  # SDK AWS (DynamoDB + S3)
import os  # Accès aux variables d’environnement
import csv  # Création de fichiers CSV
import io  # Gestion des fichiers en mémoire
from datetime import datetime, timedelta  # Gestion des dates
from boto3.dynamodb.conditions import Key  # Pour faire des requêtes DynamoDB


# ================================
# 2. Fonction principale Lambda
# ================================

def lambda_handler(event, context):
    # Initialisation des services AWS
    dynamodb = boto3.resource('dynamodb')  # Connexion à DynamoDB
    s3 = boto3.client('s3')  # Connexion à S3

    # Récupération des variables d’environnement
    bucket_name = os.environ['S3_BUCKET_NAME']  # Bucket S3
    table_name = os.environ['DYNAMODB_TABLE']  # Table DynamoDB

    # Accès à la table DynamoDB
    table = dynamodb.Table(table_name)

    # ================================
    # 3. Définition de la période (7 jours)
    # ================================

    aujourd_hui = datetime.utcnow()  # Date actuelle (UTC)
    il_y_a_7_jours = aujourd_hui - timedelta(days=7)  # Date il y a 7 jours

    print(f"📅 Export du {il_y_a_7_jours.strftime('%Y-%m-%d')} au {aujourd_hui.strftime('%Y-%m-%d')}")

    # Liste des villes à analyser
    villes = ['Dakar', 'Thies', 'Saint-Louis', 'Bamako', 'Abidjan', 'Ouagadougou']

    # Liste qui contiendra toutes les données récupérées
    toutes_donnees = []

    # ================================
    # 4. Lecture des données DynamoDB
    # ================================

    # Pour chaque ville
    for ville in villes:
        try:
            # Pour chaque jour des 7 derniers jours
            for i in range(7):

                # Construction de la date (format YYYY-MM-DD)
                date = (il_y_a_7_jours + timedelta(days=i)).strftime('%Y-%m-%d')

                # Clé composite : ville#date (ex: Dakar#2026-03-20)
                ville_date = f"{ville}#{date}"

                # Requête DynamoDB (partition key = ville_date)
                response = table.query(
                    KeyConditionExpression=Key('ville_date').eq(ville_date)
                )

                # Récupération des items (résultats)
                items = response.get('Items', [])

                # ================================
                # 5. Transformation des données
                # ================================

                for item in items:
                    toutes_donnees.append({
                        'ville': ville,
                        'date': date,
                        'heure': item.get('heure', ''),

                        # Conversion en float pour garantir le type numérique
                        'temperature': float(item.get('temperature', 0)),
                        'temp_min': float(item.get('temp_min', 0)),
                        'temp_max': float(item.get('temp_max', 0)),
                        'humidite': float(item.get('humidite', 0)),
                        'pression': float(item.get('pression', 0)),
                        'vent_kmh': float(item.get('vent_kmh', 0)),
                        'precipitation_mm': float(item.get('precipitation_mm', 0)),

                        'condition': item.get('condition', '')
                    })

            # Log du nombre d’enregistrements pour la ville
            print(f"✅ {ville} → {len([d for d in toutes_donnees if d['ville'] == ville])} enregistrements")

        # Gestion des erreurs
        except Exception as e:
            print(f"❌ Erreur pour {ville} : {str(e)}")

    # ================================
    # 6. Vérification des données
    # ================================

    # Si aucune donnée trouvée
    if not toutes_donnees:
        print("⚠️ Aucune donnée trouvée pour cette semaine")
        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'Aucune donnée à exporter'})
        }

    # ================================
    # 7. Création du fichier CSV
    # ================================

    # Création d’un fichier en mémoire (pas sur disque)
    output = io.StringIO()

    # Colonnes du CSV
    colonnes = [
        'ville', 'date', 'heure', 'temperature',
        'temp_min', 'temp_max', 'humidite',
        'pression', 'vent_kmh', 'precipitation_mm', 'condition'
    ]

    # Création du writer CSV
    writer = csv.DictWriter(output, fieldnames=colonnes)

    # Écriture de l’en-tête
    writer.writeheader()

    # Écriture des données
    writer.writerows(toutes_donnees)

    # ================================
    # 8. Sauvegarde dans S3
    # ================================

    # Nom du fichier avec la date du jour
    nom_fichier = f"reports/rapport_meteo_semaine_{aujourd_hui.strftime('%Y-%m-%d')}.csv"

    # Upload vers S3
    s3.put_object(
        Bucket=bucket_name,
        Key=nom_fichier,
        Body=output.getvalue().encode('utf-8'),  # Conversion en bytes
        ContentType='text/csv'
    )

    # ================================
    # 9. Logs de résumé
    # ================================

    print(f"\n📊 Résumé export :")
    print(f"   Total enregistrements : {len(toutes_donnees)}")
    print(f"   Fichier : s3://{bucket_name}/{nom_fichier}")

    # ================================
    # 10. Retour de la fonction
    # ================================

    return {
        'statusCode': 200,
        'body': json.dumps({
            'total_enregistrements': len(toutes_donnees),
            'fichier_csv': nom_fichier,
            'periode': f"{il_y_a_7_jours.strftime('%Y-%m-%d')} → {aujourd_hui.strftime('%Y-%m-%d')}"
        })
    }
