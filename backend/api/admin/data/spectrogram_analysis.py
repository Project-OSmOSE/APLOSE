"""API data spectrogram analysis administration"""

from django.contrib import admin
from django.db import transaction
from django.db.models import QuerySet
from django_extension.admin import ExtendedModelAdmin

from backend.api.models import SpectrogramAnalysis
from backend.storage.resolvers._osekit import OSEkitResolver


def store_paths(analysis: SpectrogramAnalysis):
    """Store spectrogram and audio paths in database"""
    # pylint: disable=broad-exception-raised
    # Only process one analysis

    if analysis.legacy:
        relations = list(
            analysis.spectrogram_relations.filter(spectrogram_path__isnull=True)
        )
        for relation in relations:
            paths = relation.get_legacy_paths()
            relation.audio_path = paths["audio"]
            relation.spectrogram_path = paths["spectrogram"]
        analysis.spectrogram_relations.model.objects.bulk_update(
            relations, ["audio_path", "spectrogram_path"], batch_size=1000
        )
        return

    # pylint: disable=protected-access
    spectro_dataset = OSEkitResolver._get_spectro_dataset(analysis=analysis)
    if not spectro_dataset:
        raise Exception(f"Cannot found spectro_dataset for analysis: {analysis}")

    relations_by_dates = {}
    for relation in analysis.spectrogram_relations.select_related(
        "spectrogram"
    ).order_by("pk"):
        key = (relation.spectrogram.start, relation.spectrogram.end)
        relations_by_dates.setdefault(key, relation)

    to_update = []
    for spectro_data in spectro_dataset.data:
        relation = relations_by_dates.get((spectro_data.begin, spectro_data.end))
        if relation is None:
            continue
        paths = relation.get_paths(
            spectro_data=spectro_data, spectro_dataset=spectro_dataset
        )
        relation.audio_path = paths["audio"]
        relation.spectrogram_path = paths["spectrogram"]
        to_update.append(relation)

    with transaction.atomic():
        analysis.spectrogram_relations.model.objects.bulk_update(
            to_update, ["audio_path", "spectrogram_path"], batch_size=1000
        )


@admin.register(SpectrogramAnalysis)
class SpectrogramAnalysisAdmin(ExtendedModelAdmin):
    """SpectrogramAnalysis presentation in DjangoAdmin"""

    list_display = (
        "id",
        "name",
        "created_at",
        "description",
        "owner",
        "path",
        "dataset",
        "data_duration",
        "fft",
        "colormap",
        "dynamic",
        "start",
        "end",
        "legacy",
        "list_frequency_scale_parts",
    )
    search_fields = ["id", "name", "dataset__name"]

    def dynamic(self, obj: SpectrogramAnalysis) -> str:
        """Get dynamic min and max in one field"""
        return f"{obj.dynamic_min} - {obj.dynamic_max}"

    @admin.display(description="Frequency scale parts")
    def list_frequency_scale_parts(self, obj: SpectrogramAnalysis):
        """show_labels"""
        return self.list_queryset(obj.frequency_scale_parts.all())

    actions = [
        "store_paths",
    ]

    @admin.action(description="Store paths")
    def store_paths(self, request, queryset: QuerySet[SpectrogramAnalysis]):
        """Store spectrogram and audio paths in database"""
        # Only process one analysis
        analysis = queryset.first()
        if analysis is not None:
            store_paths(analysis=analysis)
