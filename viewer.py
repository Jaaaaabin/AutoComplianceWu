from Interfaces.pipeline.start_ifc_spotter import main as start_ifc_spotter

def call_ifc_spotter(
    **kwargs):
    return start_ifc_spotter(**kwargs)

if __name__ == "__main__":
    call_ifc_spotter()